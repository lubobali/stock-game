"""Copy the progress of all players to a file, and check copies.

copy_progress.py copy ENDPOINT FOLDER    Make a new copy. Older copies stay.
copy_progress.py check FILE              Is this copy complete? Run this before a restore.

A good copy is two files: the rows (.csv) and their fingerprint (.sha256). The fingerprint is
written last, so a copy without one was never finished.
"""

import csv
import hashlib
import io
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from databricks.sdk import WorkspaceClient
from lakebase import open_database

# Always this order, whatever the order in the table is. The restore names the same columns.
COLUMNS = "player, game, level, day, finished_at"


class BadCopyError(Exception):
    """This copy must not be used."""


def count_days(content: bytes) -> int:
    """Count the finished days. Every level must have day 1, 2, 3 and so on, without a hole."""
    first_line = content.split(b"\n", 1)[0].decode()
    if first_line != COLUMNS.replace(" ", ""):
        raise BadCopyError(f"wrong first line: {first_line}")
    levels = defaultdict(list)
    for row in csv.DictReader(io.StringIO(content.decode(), newline="")):
        levels[row["player"], row["game"], row["level"]].append(int(row["day"]))
    for (_, game, level), days in levels.items():
        if sorted(days) != list(range(1, len(days) + 1)):
            raise BadCopyError(f"missing day in game {game}, level {level}: {sorted(days)}")
    return sum(map(len, levels.values()))


def same_as(content: bytes, fingerprint: str, file: Path) -> None:
    if hashlib.sha256(content).hexdigest() != fingerprint:
        raise BadCopyError(f"{file} was changed or cut off")


def check_copy(file: Path) -> int:
    """How many finished days are in this copy? Fails if the copy is not complete."""
    mark = file.with_suffix(".sha256")
    if not mark.exists():
        raise BadCopyError(f"{file} was never finished")
    content = file.read_bytes()
    same_as(content, mark.read_text().split(" ")[0], file)
    return count_days(content)


def copy_progress(connection: psycopg.Connection, folder: Path) -> Path:
    file = folder / f"finished_days_{datetime.now(UTC):%Y-%m-%dT%H%M%S.%fZ}.csv"
    with connection.cursor() as cursor:
        with cursor.copy(
            f"COPY game.finished_days ({COLUMNS}) TO STDOUT (FORMAT csv, HEADER)"
        ) as rows:
            content = b"".join(rows)
        sent = cursor.rowcount
    fingerprint = hashlib.sha256(content).hexdigest()
    file.write_bytes(content)
    same_as(file.read_bytes(), fingerprint, file)
    days = count_days(content)
    if days != sent:
        raise BadCopyError(f"{file} has {days} days, the database sent {sent}")
    file.with_suffix(".sha256").write_text(f"{fingerprint}  {file.name}\n")
    print(f"Copied and checked {check_copy(file)} finished days: {file}")
    return file


def copy_from_databricks(endpoint: str, folder: str) -> None:
    with open_database(WorkspaceClient(), endpoint) as connection:
        copy_progress(connection, Path(folder))


if __name__ == "__main__":
    if sys.argv[1] == "copy":
        copy_from_databricks(*sys.argv[2:])
    else:
        print(f"Good copy with {check_copy(Path(sys.argv[2]))} finished days")
