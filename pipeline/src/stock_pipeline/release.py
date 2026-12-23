"""Are these exactly the approved price files?

A release is one folder. `manifest.json` has the fingerprint of every file, and the name of the
folder is the fingerprint of the manifest. The approved name is in git.
"""

import json
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path

MANIFEST = "manifest.json"


class WrongFilesError(Exception):
    """These files must not be used. The message has only file names."""


def fingerprint(content: bytes) -> str:
    return sha256(content).hexdigest()


def fingerprints(folder: Path) -> dict[str, str]:
    """Of every file except the manifest."""
    return {
        file.relative_to(folder).as_posix(): fingerprint(file.read_bytes())
        for file in sorted(folder.rglob("*"))
        if file.is_file() and file != folder / MANIFEST
    }


def read_manifest(content: bytes, approved: str) -> tuple[str, dict[str, str]]:
    """The fingerprint of the engine, and the expected files."""
    if fingerprint(content) != approved:
        raise WrongFilesError("this is not the approved release")
    manifest = json.loads(content)
    return manifest["engine"], manifest["files"]


def compare(expected: Mapping[str, str], found: Mapping[str, str]) -> None:
    problems = {
        "missing": expected.keys() - found.keys(),
        "not expected": found.keys() - expected.keys(),
        "changed": {
            name for name in expected.keys() & found.keys() if expected[name] != found[name]
        },
    }
    text = [f"{what}: {', '.join(sorted(names))}" for what, names in problems.items() if names]
    if text:
        raise WrongFilesError("; ".join(text))


def check_folder(folder: Path, approved: str) -> str:
    """Fails if one file is missing, changed or too many. Returns the engine's fingerprint."""
    manifest = folder / MANIFEST
    if not manifest.is_file():
        raise WrongFilesError("there is no manifest, so the upload was never finished")
    engine, expected = read_manifest(manifest.read_bytes(), approved)
    compare(expected, fingerprints(folder))
    return engine


def approved_rows(file: Path, release: str, level_count: int) -> str:
    """The fingerprint of the correct rows. `approved.json` is in git and shows no prices."""
    approved = json.loads(file.read_text("utf-8"))
    if release != approved["release"]:
        raise WrongFilesError("this is not the approved release")
    if str(level_count) not in approved["rows"]:
        raise WrongFilesError(f"there are no approved rows for {level_count} levels")
    return approved["rows"][str(level_count)]
