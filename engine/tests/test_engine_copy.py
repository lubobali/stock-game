"""Each project has a copy of the engine. A changed copy must never go unnoticed."""

from pathlib import Path

import pytest
from copy_engine import copy_engine
from fingerprint import FINGERPRINT_FILE, CopyError, check_copy, fingerprint


@pytest.fixture
def engine(tmp_path: Path) -> Path:
    folder = tmp_path / "engine"
    (folder / "src").mkdir(parents=True)
    (folder / "src" / "a.py").write_text("one")
    (folder / "b.py").write_text("two")
    return folder


@pytest.fixture
def project(tmp_path: Path, engine: Path) -> Path:
    folder = tmp_path / "project"
    folder.mkdir()
    copy_engine(engine, folder)
    return folder


def test_a_fresh_copy_passes_and_matches_the_engine(engine: Path, project: Path) -> None:
    check_copy(project)
    assert fingerprint(project / "engine") == fingerprint(engine)
    assert (project / "engine" / "src" / "a.py").read_text() == "one"


def test_a_changed_file_is_noticed(project: Path) -> None:
    (project / "engine" / "b.py").write_text("changed")
    with pytest.raises(CopyError):
        check_copy(project)


def test_an_added_file_is_noticed(project: Path) -> None:
    (project / "engine" / "extra.py").write_text("")
    with pytest.raises(CopyError):
        check_copy(project)


def test_a_renamed_file_is_noticed(project: Path) -> None:
    (project / "engine" / "b.py").rename(project / "engine" / "c.py")
    with pytest.raises(CopyError):
        check_copy(project)


def test_a_removed_file_is_noticed(project: Path) -> None:
    (project / "engine" / "b.py").unlink()
    with pytest.raises(CopyError):
        check_copy(project)


def test_text_moved_from_one_file_to_another_is_noticed(project: Path) -> None:
    (project / "engine" / "b.py").write_text("one")
    (project / "engine" / "src" / "a.py").write_text("two")
    with pytest.raises(CopyError):
        check_copy(project)


def test_a_missing_fingerprint_is_an_error_and_is_not_created(project: Path) -> None:
    (project / FINGERPRINT_FILE).unlink()
    with pytest.raises(CopyError):
        check_copy(project)
    assert not (project / FINGERPRINT_FILE).exists()


@pytest.mark.parametrize("cache", [".venv", "__pycache__", ".pytest_cache", ".ruff_cache"])
def test_caches_are_not_copied_and_do_not_count(engine: Path, tmp_path: Path, cache: str) -> None:
    before = fingerprint(engine)
    (engine / "src" / cache).mkdir()
    (engine / "src" / cache / "x").write_text("cache")
    assert fingerprint(engine) == before
    other = tmp_path / "other"
    other.mkdir()
    copy_engine(engine, other)
    assert not (other / "engine" / "src" / cache).exists()


def test_a_new_copy_replaces_the_old_one(engine: Path, project: Path) -> None:
    (engine / "b.py").rename(engine / "new.py")
    copy_engine(engine, project)
    check_copy(project)
    assert not (project / "engine" / "b.py").exists()
    assert (project / "engine" / "new.py").exists()


def test_a_copy_that_someone_edited_is_not_overwritten(engine: Path, project: Path) -> None:
    (project / "engine" / "b.py").write_text("work that would be lost")
    with pytest.raises(CopyError):
        copy_engine(engine, project)
    assert (project / "engine" / "b.py").read_text() == "work that would be lost"


def test_the_project_folder_must_exist(engine: Path, tmp_path: Path) -> None:
    with pytest.raises(CopyError):
        copy_engine(engine, tmp_path / "typo")
