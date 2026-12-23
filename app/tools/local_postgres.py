"""A small real Postgres on this computer, for the tests and for trying the page."""

import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


def _program(name: str) -> str:
    """Find a Postgres program: on the PATH, or where Ubuntu puts it."""
    ubuntu = sorted(Path("/usr/lib/postgresql").glob(f"*/bin/{name}"))
    server = shutil.which("postgres")
    beside_server = Path(server).resolve().parent / name if server else None
    if beside_server and beside_server.exists():
        return str(beside_server)
    if ubuntu:
        return str(ubuntu[-1])
    raise RuntimeError("Please install Postgres first, for example: brew install postgresql@17")


@contextmanager
def local_postgres(data: Path) -> Iterator[dict[str, str]]:
    """Run Postgres with its files in `data`. It has no network port, only a private socket."""
    # Socket paths must be short, so the socket doesn't live in `data`.
    with tempfile.TemporaryDirectory(prefix="pg", dir="/tmp") as socket:
        if not (data / "PG_VERSION").exists():
            subprocess.run(
                [_program("initdb"), "-D", data, "-U", "game", "-A", "trust", "-E", "UTF8"],
                check=True,
                capture_output=True,
            )
        control = [_program("pg_ctl"), "-D", str(data), "-w"]
        options = f"-k {socket} -c listen_addresses=''"
        subprocess.run(
            [*control, "-l", str(data / "log.txt"), "-o", options, "start"],
            check=True,
            stdout=subprocess.DEVNULL,
            env={**os.environ, "LC_ALL": "C"},
        )
        try:
            yield {"PGHOST": socket, "PGUSER": "game", "PGDATABASE": "postgres"}
        finally:
            subprocess.run([*control, "-m", "fast", "stop"], check=True, stdout=subprocess.DEVNULL)
