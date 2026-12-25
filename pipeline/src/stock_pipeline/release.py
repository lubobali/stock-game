"""Are these exactly the approved files, with the prices or with the moves of the AIs?

A release is one folder. `manifest.json` has the fingerprint of every file, and the name of the
folder is the fingerprint of the manifest. The approved name is in git.
"""

import json
import re
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path

MANIFEST = "manifest.json"
# Only these files may leave the computer.
AI_FILES = {"moves.csv", "games.csv"}
PRICE_FILE = re.compile(r"(levels|stocks|trading_days|prices/[A-Z][A-Z.-]*)\.csv")


class WrongFilesError(Exception):
    """These files must not be used. The message has only the names of files that we expect."""


def fingerprint(content: bytes) -> str:
    return sha256(content).hexdigest()


def fingerprints(folder: Path) -> dict[str, str]:
    """Of every file except the manifest."""
    return {name: fingerprint(content) for name, content in _read(folder).items()}


def _read(folder: Path) -> dict[str, bytes]:
    """Every file except the manifest. A link could show a file from another place."""
    files = sorted(folder.rglob("*"))
    if any(file.is_symlink() or not (file.is_file() or file.is_dir()) for file in files):
        raise WrongFilesError("there is a link or something else that is not a normal file")
    return {
        file.relative_to(folder).as_posix(): file.read_bytes()
        for file in files
        if file.is_file() and file != folder / MANIFEST
    }


def read_manifest(content: bytes, approved: str) -> tuple[str, dict[str, str]]:
    """The fingerprint of the engine, and the expected files. It has nothing else in it."""
    if fingerprint(content) != approved:
        raise WrongFilesError("this is not the approved release")
    manifest = json.loads(content)
    if manifest.keys() != {"engine", "files"}:
        raise WrongFilesError("the manifest has other parts than the engine and the files")
    files = manifest["files"]
    if files.keys() != AI_FILES and not all(map(PRICE_FILE.fullmatch, files)):
        raise WrongFilesError("the manifest has an unknown file, or one of the AI files is missing")
    return manifest["engine"], files


def compare(expected: Mapping[str, str], found: Mapping[str, str]) -> None:
    """The name of a file that we don't know stays private."""
    both = expected.keys() & found.keys()
    problems = {
        "missing": expected.keys() - both,
        "changed": {name for name in both if expected[name] != found[name]},
    }
    text = [f"{what}: {', '.join(sorted(names))}" for what, names in problems.items() if names]
    if unknown := len(found.keys() - both):
        text.append(f"not expected: {unknown} file{'s' if unknown > 1 else ''}")
    if text:
        raise WrongFilesError("; ".join(text))


def read_folder(folder: Path, approved: str) -> tuple[str, dict[str, bytes]]:
    """The engine's fingerprint and the content of every file, with the manifest.

    Use only this content. Whoever reads a file again could get something that nobody checked.
    """
    manifest = folder / MANIFEST
    if not manifest.is_file():
        raise WrongFilesError("there is no manifest, so the upload was never finished")
    files = _read(folder)
    content = manifest.read_bytes()
    engine, expected = read_manifest(content, approved)
    compare(expected, {name: fingerprint(file) for name, file in files.items()})
    return engine, {**files, MANIFEST: content}


def check_folder(folder: Path, approved: str) -> str:
    """Fails if one file is missing, changed or too many. Returns the engine's fingerprint."""
    return read_folder(folder, approved)[0]


def approved_rows(file: Path, release: str, level_count: int) -> tuple[str, str]:
    """The fingerprints of the correct rows of the levels, and of the complete history.

    `approved.json` is in git and shows no prices.
    """
    approved = json.loads(file.read_text("utf-8"))
    if release != approved["release"]:
        raise WrongFilesError("this is not the approved release")
    if str(level_count) not in approved["rows"]:
        raise WrongFilesError(f"there are no approved rows for {level_count} levels")
    return approved["rows"][str(level_count)], approved["history"]
