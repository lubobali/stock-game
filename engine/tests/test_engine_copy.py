"""Each project has a copy of the engine. A changed copy must never go unnoticed."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from copy_engine import NEEDED, WORK_FOLDER, compare, copy_engine
from fingerprint import FINGERPRINT_FILE, CopyError, check_copy, fingerprint


@pytest.fixture
def engine(tmp_path: Path) -> Path:
    folder = tmp_path / "engine"
    for name in NEEDED:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(name)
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


def everything(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


@pytest.mark.parametrize("place", [".", "engine", "engine/src"])
def test_the_engine_is_never_copied_onto_or_into_itself(
    engine: Path, tmp_path: Path, place: str
) -> None:
    (tmp_path / FINGERPRINT_FILE).write_text(fingerprint(engine))
    before = everything(tmp_path)
    with pytest.raises(CopyError, match="itself"):
        copy_engine(engine, tmp_path / place)
    assert everything(tmp_path) == before


def test_an_empty_or_missing_engine_is_refused(tmp_path: Path, project: Path) -> None:
    before = everything(project)
    (tmp_path / "empty").mkdir()
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "notes.md").write_text("not an engine")
    with pytest.raises(CopyError, match="not a whole engine"):
        copy_engine(tmp_path / "notes", project)
    for source in ("empty", "missing"):
        with pytest.raises(CopyError, match="no engine"):
            copy_engine(tmp_path / source, project)
    assert everything(project) == before
    shutil.rmtree(project / "engine")
    with pytest.raises(CopyError, match="no engine"):
        check_copy(project)


@pytest.mark.parametrize(
    ("stop_at", "call"),
    [("copy2", 1), ("copy2", 2), ("rename", 1), ("rename", 2), ("replace", 1)],
)
def test_a_copy_that_fails_leaves_the_old_one_untouched(
    engine: Path, project: Path, monkeypatch: pytest.MonkeyPatch, stop_at: str, call: int
) -> None:
    before = everything(project)
    (engine / "b.py").write_text("newer")
    owner = shutil if stop_at == "copy2" else Path
    real, calls = getattr(owner, stop_at), []

    def fail_once(*args: object) -> object:
        calls.append(args)
        if len(calls) == call:
            raise OSError("disk full")
        return real(*args)

    monkeypatch.setattr(owner, stop_at, fail_once)
    with pytest.raises(OSError, match="disk full"):
        copy_engine(engine, project)
    assert everything(project) == before
    check_copy(project)


def test_leftovers_of_a_stopped_copy_are_never_deleted(engine: Path, project: Path) -> None:
    (project / WORK_FOLDER).mkdir()
    (project / WORK_FOLDER / "old.py").write_text("maybe the only copy")
    before = everything(project)
    with pytest.raises(CopyError, match="stopped"):
        copy_engine(engine, project)
    assert everything(project) == before


def test_nothing_is_left_over_after_a_good_copy(engine: Path, project: Path) -> None:
    copy_engine(engine, project)
    assert {path.name for path in project.iterdir()} == {"engine", FINGERPRINT_FILE}


def test_links_are_refused(tmp_path: Path, project: Path) -> None:
    (tmp_path / "outside").mkdir()
    (project / "engine" / "link").symlink_to(tmp_path / "outside")
    with pytest.raises(CopyError, match="link"):
        check_copy(project)


def test_an_engine_folder_that_is_a_link_is_refused(engine: Path, project: Path) -> None:
    shutil.rmtree(project / "engine")
    (project / "engine").symlink_to(engine)
    with pytest.raises(CopyError, match="link"):
        check_copy(project)
    with pytest.raises(CopyError):
        copy_engine(engine, project)


def test_compare_notices_an_old_copy_and_a_lost_run_permission(engine: Path, project: Path) -> None:
    compare(engine, project)
    (engine / "b.py").chmod(0o755)
    with pytest.raises(CopyError, match="permission"):
        compare(engine, project)
    (engine / "b.py").write_text("newer")
    with pytest.raises(CopyError, match="older"):
        compare(engine, project)


def test_the_check_command_reports_an_old_copy_and_changes_nothing(tmp_path: Path) -> None:
    real = Path(__file__).resolve().parent.parent
    project = tmp_path / "game"
    project.mkdir()
    copy_engine(real, project)
    command = [sys.executable, "-B", str(real / "tools" / "copy_engine.py"), "--check", project]
    assert subprocess.run(command, check=False).returncode == 0
    (project / "engine" / "README.md").write_text("another version")
    (project / FINGERPRINT_FILE).write_text(fingerprint(project / "engine"))
    before = everything(project)
    assert subprocess.run(command, check=False).returncode == 1
    assert everything(project) == before


@pytest.mark.parametrize("name", NEEDED)
def test_an_engine_without_a_needed_file_is_refused(engine: Path, project: Path, name: str) -> None:
    before = everything(project)
    (engine / name).unlink()
    with pytest.raises(CopyError, match=name):
        copy_engine(engine, project)
    (engine / name).mkdir()  # a folder with the right name is not enough
    (engine / name / "x").write_text("")
    with pytest.raises(CopyError, match=name):
        copy_engine(engine, project)
    assert everything(project) == before


def test_every_file_of_the_real_engine_that_does_work_is_needed() -> None:
    real = Path(__file__).parents[1]
    code = {
        path.relative_to(real).as_posix()
        for folder in ("src", "tests", "tools")
        for path in (real / folder).rglob("*.py")
    }
    assert code < set(NEEDED)
