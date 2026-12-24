"""Pack the approved engine into one file for the app: python tools/pack_engine.py

Databricks gets only this folder, so the engine must come along. The package is made from a copy,
because the approved engine folder may never change, not even by a build.
"""

import shutil
import subprocess
import tempfile
from pathlib import Path

from fingerprint import check_copy

APP = Path(__file__).parents[1]
PACKAGES = APP / "packages"


def pack(project: Path, packages: Path) -> Path:
    """`project` has the engine and its fingerprint."""
    check_copy(project)
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "engine"
        copy.mkdir()
        shutil.copy(project / "engine" / "pyproject.toml", copy)
        ignore = shutil.ignore_patterns("__pycache__", ".DS_Store")
        shutil.copytree(project / "engine" / "src", copy / "src", ignore=ignore)
        build = ["uv", "build", "--wheel", "--quiet", "--out-dir", folder, str(copy)]
        subprocess.run(build, check=True)
        (made,) = Path(folder).glob("*.whl")
        packages.mkdir(exist_ok=True)
        return Path(shutil.copy(made, packages))


if __name__ == "__main__":
    print(pack(APP.parent, PACKAGES).name)
