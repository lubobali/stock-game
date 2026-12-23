"""Copy the engine into one or more projects and save its fingerprint there.

python engine/tools/copy_engine.py databricks          copy
python engine/tools/copy_engine.py --check databricks  only compare with this engine
"""

import os
import shutil
import sys
from pathlib import Path

from fingerprint import FINGERPRINT_FILE, CopyError, check_copy, engine_files, fingerprint

WORK_FOLDER = ".engine-update"
NEEDED = (
    "pyproject.toml",
    "uv.lock",
    "check.sh",
    "src/stock_engine/__init__.py",
    "src/stock_engine/best.py",
    "src/stock_engine/errors.py",
    "src/stock_engine/game_round.py",
    "src/stock_engine/limits.py",
    "src/stock_engine/play.py",
    "src/stock_engine/portfolio.py",
    "src/stock_engine/results.py",
    "src/stock_engine/rounding.py",
    "tests/full_search.py",
    "tests/simple_rules.py",
    "tests/strategies.py",
    "tests/test_best.py",
    "tests/test_engine_copy.py",
    "tests/test_game_round.py",
    "tests/test_planted_bugs.py",
    "tests/test_play_day.py",
    "tests/test_play_round.py",
    "tests/test_random_days.py",
    "tests/test_results.py",
    "tests/test_rounding.py",
    "tools/copy_engine.py",
    "tools/fingerprint.py",
    "tools/measure.py",
    "tools/planted_bugs.py",
)


def copy_engine(engine: Path, project: Path) -> None:
    """Replace the project's copy. If anything fails, the old copy stays as it was.

    Refuses if someone edited the old copy. The new copy is built and checked in a work folder
    first. If the computer stops in the middle, the old copy is still in that work folder.
    """
    if not project.is_dir():
        raise CopyError(f"{project} doesn't exist")
    target = project / "engine"
    if _inside(project, engine) or (target.exists() and _inside(engine, target)):
        raise CopyError(f"the engine can't be copied onto or into itself: {target}")
    approved = fingerprint(engine)
    missing = [name for name in NEEDED if not (engine / name).is_file()]
    if missing:
        raise CopyError(f"{engine} is not a whole engine, it has no {missing[0]}")
    if target.exists():
        check_copy(project)

    work = project / WORK_FOLDER
    if work.exists():
        raise CopyError(f"{work} is left from a copy that was stopped. Look inside it first")
    work.mkdir()
    new, old, saved = work / "new", work / "old", work / FINGERPRINT_FILE
    installed = False
    try:
        for path in engine_files(engine):
            (new / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(engine / path, new / path)
        if fingerprint(new) != approved:
            raise CopyError("the new copy is different from the engine")
        saved.write_text(approved + "\n")
        if target.exists():
            check_copy(project)  # nobody changed it while we were copying
            target.rename(old)
        new.rename(target)
        installed = True
        saved.replace(project / FINGERPRINT_FILE)
    except BaseException:
        if installed:
            target.rename(new)
        if old.exists():
            old.rename(target)
        shutil.rmtree(work)
        raise
    shutil.rmtree(work)


def _inside(path: Path, folder: Path) -> bool:
    """True if path is the folder or is somewhere in it. Spelling and links don't matter."""
    path = path.resolve()
    places = [place for place in (path, *path.parents) if place.exists()]
    return folder.exists() and any(place.samefile(folder) for place in places)


def compare(engine: Path, project: Path) -> None:
    """The copy must match its own fingerprint and the engine that we edit."""
    check_copy(project)
    copy = project / "engine"
    if fingerprint(copy) != fingerprint(engine):
        raise CopyError(f"{copy} is older than {engine}. Copy it again")
    for path in engine_files(engine):
        if os.access(copy / path, os.X_OK) != os.access(engine / path, os.X_OK):
            raise CopyError(f"{copy / path} has a different run permission")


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
