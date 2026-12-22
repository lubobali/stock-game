"""Copy the engine into one or more projects and save its fingerprint there.

python engine/tools/copy_engine.py databricks          copy
python engine/tools/copy_engine.py --check databricks  only compare with this engine
"""

import shutil
import sys
from pathlib import Path

from fingerprint import FINGERPRINT_FILE, CopyError, check_copy, engine_files, fingerprint


def copy_engine(engine: Path, project: Path) -> None:
    """Replace the project's copy. Refuses if someone edited the old copy."""
    if not project.is_dir():
        raise CopyError(f"{project} doesn't exist")
    target = project / "engine"
    if target.exists():
        check_copy(project)
        shutil.rmtree(target)
    for path in engine_files(engine):
        (target / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(engine / path, target / path)
    (project / FINGERPRINT_FILE).write_text(fingerprint(engine) + "\n")


def compare(engine: Path, project: Path) -> None:
    """The copy must match its own fingerprint and the engine that we edit."""
    check_copy(project)
    if fingerprint(project / "engine") != fingerprint(engine):
        raise CopyError(f"{project / 'engine'} is older than {engine}. Copy it again")


if __name__ == "__main__":
    source = Path(__file__).resolve().parent.parent
    only_check = "--check" in sys.argv
    projects = [Path(name) for name in sys.argv[1:] if name != "--check"]
    if not projects:
        sys.exit("Name at least one project folder")
    try:
        for folder in projects:
            (compare if only_check else copy_engine)(source, folder)
            print(f"{folder}: {'same engine' if only_check else 'copied'}")
    except CopyError as error:
        sys.exit(f"FAILED: {error}")
