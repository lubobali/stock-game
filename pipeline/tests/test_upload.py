import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from databricks.sdk.errors import NotFound
from upload_release import LocalFolder, VolumeFolder, check_approved, upload

from stock_pipeline import release as files
from stock_pipeline.release import WrongFilesError, check_folder, fingerprints


@pytest.fixture
def release(tmp_path: Path) -> Path:
    """A made-up release: the name of the folder is the fingerprint of the manifest."""
    draft = tmp_path / "draft"
    (draft / "prices").mkdir(parents=True)
    (draft / "levels.csv").write_text("level\n1\n")
    for stock in ("AAA", "BBB"):
        (draft / "prices" / f"{stock}.csv").write_text(f"Date,Close\n2017-02-01,{len(stock)}\n")
    return finish(draft)


def finish(draft: Path, **extra: str) -> Path:
    """Write a manifest that fits these files, and give the folder its name."""
    content = {"engine": "engine-1", "files": fingerprints(draft), **extra}
    manifest = json.dumps(content).encode()
    (draft / "manifest.json").write_bytes(manifest)
    return draft.rename(draft.parent / sha256(manifest).hexdigest())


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


@pytest.mark.parametrize(
    "name", ["private-note.txt", "prices/note.txt", "levels.csv.txt", "moves.csv", "a/b.csv"]
)
def test_an_unknown_file_is_never_sent_although_the_manifest_fits(
    release: Path, there: LocalFolder, name: str
) -> None:
    (release / name).parent.mkdir(exist_ok=True)
    (release / name).write_text("private")
    release = finish(release)
    with pytest.raises(WrongFilesError, match="unknown file") as problem:
        upload(release, release.name, there)
    assert "note" not in str(problem.value)
    assert there.written == []


def test_a_release_of_the_ais_has_exactly_its_two_files(tmp_path: Path, there: LocalFolder) -> None:
    draft = tmp_path / "ai"
    draft.mkdir()
    (draft / "moves.csv").write_text("moves")
    release = finish(draft)
    with pytest.raises(WrongFilesError, match="unknown file"):
        upload(release, release.name, there)
    (release / "games.csv").write_text("games")
    release = finish(release)
    assert upload(release, release.name, there) == 3


def test_extra_text_in_the_manifest_is_never_sent(release: Path, there: LocalFolder) -> None:
    release = finish(release, note="private")
    with pytest.raises(WrongFilesError, match="manifest"):
        upload(release, release.name, there)
    assert there.written == []


@pytest.mark.parametrize("name", ["levels.csv", "prices", "manifest.json"])
def test_a_link_to_another_place_is_never_sent(
    release: Path, there: LocalFolder, name: str
) -> None:
    (release / name).rename(release.parent / "somewhere-else")
    (release / name).symlink_to(release.parent / "somewhere-else")
    with pytest.raises(WrongFilesError, match="link"):
        upload(release, release.name, there)
    assert there.written == []


def test_only_the_bytes_that_were_checked_are_sent(
    release: Path, there: LocalFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every file is changed in the moment after the check."""
    compare, right = files.compare, (release / "levels.csv").read_bytes()

    def change_after(expected: dict, found: dict) -> None:
        compare(expected, found)
        for file in release.rglob("*.*"):
            file.write_text("private")

    monkeypatch.setattr(files, "compare", change_after)
    upload(release, release.name, there)
    assert there.read("levels.csv") == right
    assert all(b"private" not in there.read(name) for name in there.names())


def test_only_a_release_that_is_approved_in_git_is_sent(tmp_path: Path) -> None:
    (tmp_path / "approved.json").write_text(json.dumps({"release": "prices"}))
    with pytest.raises(SystemExit, match="not approved"):
        check_approved("ai", tmp_path)
    (tmp_path / "approved_ai.json").write_text(json.dumps({"release": "ai"}))
    for name in ("prices", "ai"):
        check_approved(name, tmp_path)
    with pytest.raises(SystemExit, match="not approved"):
        check_approved("other", tmp_path)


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
        (lambda f: (f / "prices" / "NEW.csv").write_text("x"), "not expected: 1 file"),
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


class Volume:
    """Like the file service of Databricks: a file needs its folder first."""

    def __init__(self) -> None:
        self.folders, self.saved = {"/Volumes/a/b/files"}, {}

    def create_directory(self, path: str) -> None:
        parts = path.split("/")
        self.folders |= {"/".join(parts[:end]) for end in range(5, len(parts) + 1)}

    def upload(self, path: str, contents: BytesIO, *, overwrite: bool) -> None:
        if path.rsplit("/", 1)[0] not in self.folders:
            raise NotFound("no such folder")
        assert path not in self.saved or overwrite
        self.saved[path] = contents.read()

    def download(self, path: str) -> SimpleNamespace:
        return SimpleNamespace(contents=BytesIO(self.saved[path]))

    def list_directory_contents(self, path: str) -> list[SimpleNamespace]:
        if path not in self.folders:
            raise NotFound("no such folder")
        inside = {
            **dict.fromkeys(self.folders, True),
            **dict.fromkeys(self.saved, False),
        }
        return [
            SimpleNamespace(path=name, is_directory=folder)
            for name, folder in inside.items()
            if name.rsplit("/", 1)[0] == path
        ]


def test_the_real_way_to_databricks_puts_every_file_in_its_place(release: Path) -> None:
    volume = Volume()
    folder = f"/Volumes/a/b/files/{release.name}"
    there = VolumeFolder(SimpleNamespace(files=volume), folder)  # type: ignore[arg-type]
    assert upload(release, release.name, there) == 4
    files = {f.relative_to(release).as_posix(): f.read_bytes() for f in release.rglob("*.*")}
    assert volume.saved == {f"{folder}/{name}": content for name, content in files.items()}
    assert upload(release, release.name, there) == 0
