"""One hash for the whole engine, to prove that a copy is unchanged.

Check a project's copy:  python engine/tools/fingerprint.py PROJECT_FOLDER
"""

import hashlib
import json
import sys
from pathlib import Path

FINGERPRINT_FILE = "ENGINE_FINGERPRINT"
IGNORED = {
    ".DS_Store",
    ".hypothesis",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
}


class CopyError(Exception):
    """The copy of the engine can't be trusted."""


def engine_files(engine: Path) -> list[Path]:
    """Every engine file except caches, always in the same order. Links are refused."""
    if engine.is_symlink():
        raise CopyError(f"{engine} is a link, not a real folder")
    files = []
    for path in engine.rglob("*"):
        short = path.relative_to(engine)
        if not IGNORED.isdisjoint(short.parts):
            continue
        if path.is_symlink():
            raise CopyError(f"{path} is a link, not a real file or folder")
        if path.is_file():
            files.append(short)
    if not files:
        raise CopyError(f"there is no engine in {engine}")
    return sorted(files, key=lambda path: path.as_posix())


def fingerprint(engine: Path) -> str:
    """A hash of every file's path and content."""
    listing = [
        [path.as_posix(), hashlib.sha256((engine / path).read_bytes()).hexdigest()]
        for path in engine_files(engine)
    ]
    return hashlib.sha256(json.dumps(listing).encode()).hexdigest()


def check_copy(project: Path) -> None:
    """Compare a project's copy with its saved fingerprint. Never creates a new one."""
    saved = project / FINGERPRINT_FILE
    if not saved.is_file():
        raise CopyError(f"{saved} is missing")
    if saved.read_text().strip() != fingerprint(project / "engine"):
        raise CopyError(f"{project / 'engine'} is not the approved engine")


if __name__ == "__main__":
    try:
        check_copy(Path(sys.argv[1]))
    except CopyError as error:
        sys.exit(f"FAILED: {error}")
    print("The engine copy matches its fingerprint.")
