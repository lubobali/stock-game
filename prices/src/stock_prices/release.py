"""Put everything that Databricks needs into one folder that never changes again.

The name of the folder is the fingerprint of its content. The name of the approved release is in
git (`release.txt`), so a changed file can't hide behind a changed list.
"""

import json
import shutil
from collections.abc import Mapping, Sequence
from hashlib import sha256
from pathlib import Path

from stock_prices.tables import Table, write

MANIFEST = "manifest.json"


class BadReleaseError(Exception):
    """This is not the approved release."""


def _fingerprints(folder: Path) -> dict[str, str]:
    return {
        file.relative_to(folder).as_posix(): sha256(file.read_bytes()).hexdigest()
        for file in sorted(folder.rglob("*"))
        if file.is_file() and file != folder / MANIFEST
    }


def make_release(
    prices: Path, stocks: Sequence[str], lists: Mapping[str, Table], engine: str, releases: Path
) -> Path:
    unfinished = releases / "unfinished"
    shutil.rmtree(unfinished, ignore_errors=True)
    (unfinished / "prices").mkdir(parents=True)
    for stock in stocks:
        shutil.copyfile(prices / f"{stock}.csv", unfinished / "prices" / f"{stock}.csv")
    for name, table in lists.items():
        write(unfinished / f"{name}.csv", table)
    manifest = json.dumps({"engine": engine, "files": _fingerprints(unfinished)}, indent=1)
    (unfinished / MANIFEST).write_text(manifest + "\n", encoding="utf-8")
    release = releases / sha256((unfinished / MANIFEST).read_bytes()).hexdigest()
    if release.exists():
        check_release(release, release.name)
        shutil.rmtree(unfinished)
    else:
        unfinished.replace(release)
    return release


def check_release(folder: Path, name: str) -> None:
    """Are these exactly the approved files?"""
    manifest = (folder / MANIFEST).read_bytes()
    if sha256(manifest).hexdigest() != name:
        raise BadReleaseError("this is not the expected release")
    expected, found = json.loads(manifest)["files"], _fingerprints(folder)
    problems = {
        "missing": sorted(expected.keys() - found.keys()),
        "not expected": sorted(found.keys() - expected.keys()),
        "changed": sorted(f for f in expected.keys() & found.keys() if expected[f] != found[f]),
    }
    if text := "; ".join(
        f"{what}: {', '.join(names)}" for what, names in problems.items() if names
    ):
        raise BadReleaseError(text)
