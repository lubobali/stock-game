import json
from hashlib import sha256
from pathlib import Path

import pytest
from upload_release import LocalFolder, upload

from stock_pipeline.release import WrongFilesError, check_folder, fingerprints


@pytest.fixture
def release(tmp_path: Path) -> Path:
    """A made-up release: the name of the folder is the fingerprint of the manifest."""
    draft = tmp_path / "draft"
    (draft / "prices").mkdir(parents=True)
    (draft / "levels.csv").write_text("level\n1\n")
    for stock in ("AAA", "BBB"):
        (draft / "prices" / f"{stock}.csv").write_text(f"Date,Close\n2017-02-01,{len(stock)}\n")
    manifest = json.dumps({"engine": "engine-1", "files": fingerprints(draft)}).encode()
    (draft / "manifest.json").write_bytes(manifest)
    return draft.rename(tmp_path / sha256(manifest).hexdigest())


@pytest.fixture
def there(tmp_path: Path) -> LocalFolder:
    return LocalFolder(tmp_path / "volume")


def test_everything_arrives_and_the_manifest_comes_last(release: Path, there: LocalFolder) -> None:
    assert upload(release, release.name, there) == 4
    assert there.written[-1] == "manifest.json"
    assert check_folder(there.folder, release.name) == "engine-1"


def test_a_second_upload_sends_nothing(release: Path, there: LocalFolder) -> None:
    upload(release, release.name, there)
    assert upload(release, release.name, there) == 0


def test_an_upload_that_stopped_can_go_on(release: Path, there: LocalFolder) -> None:
    there.write("levels.csv", (release / "levels.csv").read_bytes())
    with pytest.raises(WrongFilesError, match="no manifest"):
        check_folder(there.folder, release.name)
    assert upload(release, release.name, there) == 3
    check_folder(there.folder, release.name)


def test_a_release_that_is_not_approved_never_leaves_this_computer(
    release: Path, there: LocalFolder
) -> None:
    with pytest.raises(WrongFilesError, match="not the approved"):
        upload(release, "0" * 64, there)
    (release / "prices" / "AAA.csv").write_text("Date,Close\n2017-02-01,4\n")
    with pytest.raises(WrongFilesError, match=r"changed: prices/AAA\.csv"):
        upload(release, release.name, there)
    assert there.written == []


def test_a_different_file_that_is_already_there_is_never_overwritten(
    release: Path, there: LocalFolder
) -> None:
    there.write("prices/AAA.csv", b"other")
    with pytest.raises(WrongFilesError, match=r"changed: prices/AAA\.csv"):
        upload(release, release.name, there)
    assert there.read("prices/AAA.csv") == b"other"
    assert "manifest.json" not in there.names()


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (lambda f: (f / "prices" / "AAA.csv").unlink(), r"missing: prices/AAA\.csv"),
        (lambda f: (f / "prices" / "AAA.csv").write_text("x"), r"changed: prices/AAA\.csv"),
        (lambda f: (f / "prices" / "NEW.csv").write_text("x"), r"not expected: prices/NEW\.csv"),
        (lambda f: (f / "manifest.json").write_text("{}"), "not the approved"),
    ],
)
def test_every_change_in_the_folder_is_found(
    release: Path, there: LocalFolder, damage: object, message: str
) -> None:
    upload(release, release.name, there)
    damage(there.folder)  # type: ignore[operator]
    with pytest.raises(WrongFilesError, match=message):
        check_folder(there.folder, release.name)


def test_a_file_that_is_damaged_on_the_way_is_found(release: Path, tmp_path: Path) -> None:
    class Damaged(LocalFolder):
        def write(self, name: str, content: bytes) -> None:
            super().write(name, content[:-1] if name.endswith("BBB.csv") else content)

    there = Damaged(tmp_path / "volume")
    with pytest.raises(WrongFilesError, match=r"changed: prices/BBB\.csv"):
        upload(release, release.name, there)
    assert "manifest.json" not in there.names()
