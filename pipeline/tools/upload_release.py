"""Upload the approved price files to the private folder on Databricks.

upload_release.py PROFILE RELEASES_FOLDER APPROVED_NAME VOLUME_FOLDER

It never overwrites a file. Every file is read back and compared, and the manifest goes last: a
folder without one was never finished. Running it again sends only what is missing.
"""

import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Protocol

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound

from stock_pipeline.release import MANIFEST, check_folder, compare, fingerprint, read_manifest

AT_THE_SAME_TIME = 8


class Folder(Protocol):
    def names(self) -> set[str]: ...
    def read(self, name: str) -> bytes: ...
    def write(self, name: str, content: bytes) -> None: ...


class LocalFolder:
    """A folder on this computer, to try the upload without Databricks."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.written: list[str] = []

    def names(self) -> set[str]:
        files = (file for file in self.folder.rglob("*") if file.is_file())
        return {file.relative_to(self.folder).as_posix() for file in files}

    def read(self, name: str) -> bytes:
        return (self.folder / name).read_bytes()

    def write(self, name: str, content: bytes) -> None:
        file = self.folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open("xb") as out:
            out.write(content)
        self.written.append(name)


class VolumeFolder:
    """A folder in a Unity Catalog volume."""

    def __init__(self, databricks: WorkspaceClient, folder: str) -> None:
        self.files = databricks.files
        self.folder = folder.rstrip("/")

    def names(self) -> set[str]:
        return self._names_in(self.folder)

    def _names_in(self, folder: str) -> set[str]:
        names: set[str] = set()
        try:
            for entry in self.files.list_directory_contents(folder):
                if entry.is_directory:
                    names |= self._names_in(entry.path)
                else:
                    names.add(entry.path.removeprefix(f"{self.folder}/"))
        except NotFound:
            return set()
        return names

    def read(self, name: str) -> bytes:
        with self.files.download(f"{self.folder}/{name}").contents as content:
            return content.read()

    def write(self, name: str, content: bytes) -> None:
        path = f"{self.folder}/{name}"
        # Like mkdir -p: it makes all folders on the way, and an existing one is fine.
        self.files.create_directory(path.rsplit("/", 1)[0])
        self.files.upload(path, io.BytesIO(content), overwrite=False)


def upload(release: Path, approved: str, there: Folder) -> int:
    """Returns how many files were sent."""
    check_folder(release, approved)
    manifest = (release / MANIFEST).read_bytes()
    _, expected = read_manifest(manifest, approved)
    before = there.names()
    missing = sorted(expected.keys() - before)
    with ThreadPoolExecutor(AT_THE_SAME_TIME) as pool:
        list(pool.map(lambda name: there.write(name, (release / name).read_bytes()), missing))
        names = sorted(there.names() - {MANIFEST})
        found = dict(zip(names, pool.map(lambda n: fingerprint(there.read(n)), names), strict=True))
    compare(expected, found)
    if MANIFEST in before:
        read_manifest(there.read(MANIFEST), approved)
        return len(missing)
    there.write(MANIFEST, manifest)
    read_manifest(there.read(MANIFEST), approved)
    return len(missing) + 1


def main(profile: str, releases: str, approved: str, volume: str) -> None:
    there = VolumeFolder(WorkspaceClient(profile=profile), f"{volume}/{approved}")
    sent = upload(Path(releases) / approved, approved, there)
    print(f"Sent {sent} files. All {len(there.names())} files are there and correct.")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*sys.argv[1:])
