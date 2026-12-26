"""Copy all saved games to a file, check copies, and bring one back.

copy_progress.py copy ENDPOINT FOLDER         Make a new copy. Older copies stay.
copy_progress.py check FILE                   Is this copy complete?
copy_progress.py bring_back ENDPOINT FILE     Only into empty tables. It checks the copy first.

A good copy is two files: the games (.json) and their fingerprint (.sha256). The fingerprint is
written last, so a copy without one was never finished.
"""

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from copy_checks import TABLES, BadCopyError, Tables, complete, count_days
from databricks.sdk import WorkspaceClient
from lakebase import open_database
from psycopg import sql

# The levels of saved games that could not be opened here.
WITHOUT_MARKET = """
SELECT DISTINCT start.level FROM game.level_starts AS start
WHERE NOT EXISTS (
    SELECT FROM market.levels AS stock JOIN market.history_of AS link ON link.prices = stock.version
    WHERE (stock.version, stock.level) = (start.prices, start.level)
) OR NOT EXISTS (
    SELECT FROM market.ai_results AS bot WHERE (bot.version, bot.level) = (start.ai, start.level)
) ORDER BY start.level
"""


def same_as(content: bytes, fingerprint: str, file: Path) -> None:
    if hashlib.sha256(content).hexdigest() != fingerprint:
        raise BadCopyError(f"{file} was changed or cut off")


def read_copy(file: Path) -> bytes:
    """The content of a good copy. Fails if the copy is not complete."""
    mark = file.with_suffix(".sha256")
    if not mark.exists():
        raise BadCopyError(f"{file} was never finished")
    content = file.read_bytes()
    same_as(content, mark.read_text().split(" ")[0], file)
    count_days(json.loads(content))
    return content


def check_copy(file: Path) -> int:
    """How many saved days are in this copy?"""
    return count_days(json.loads(read_copy(file)))


def _read_tables(connection: psycopg.Connection) -> bytes:
    """One question for all tables, so they are from the same moment."""
    parts = [
        sql.SQL("(SELECT coalesce(json_agg(t), '[]') FROM {} AS t)").format(_table(name))
        for name in TABLES
    ]
    row = connection.execute(sql.SQL("SELECT {}").format(sql.SQL(", ").join(parts))).fetchone()
    return json.dumps(dict(zip(TABLES, row, strict=True)), ensure_ascii=False).encode()


def _table(name: str) -> sql.Identifier:
    return sql.Identifier("game", name)


def copy_progress(connection: psycopg.Connection, folder: Path) -> Path:
    file = folder / f"games_{datetime.now(UTC):%Y-%m-%dT%H%M%S.%fZ}.json"
    content = _read_tables(connection)
    fingerprint = hashlib.sha256(content).hexdigest()
    file.write_bytes(content)
    same_as(file.read_bytes(), fingerprint, file)
    count_days(json.loads(content))
    file.with_suffix(".sha256").write_text(f"{fingerprint}  {file.name}\n")
    print(f"Copied and checked {check_copy(file)} saved days: {file}")
    return file


def bring_back(connection: psycopg.Connection, file: Path) -> int:
    """All tables or none. It never writes over a saved game.

    The jobs for the prices and the AI results must have run before: a game needs its own versions.
    """
    content = read_copy(file)
    tables: Tables = complete(json.loads(content))
    with connection.transaction():
        for name in TABLES:
            connection.execute(sql.SQL("LOCK TABLE {}").format(_table(name)))
            if connection.execute(
                sql.SQL("SELECT 1 FROM {} LIMIT 1").format(_table(name))
            ).rowcount:
                raise BadCopyError(f"the table {name} is not empty")
        for name in TABLES:
            connection.execute(
                sql.SQL(
                    "INSERT INTO {0} SELECT * FROM json_populate_recordset(null::{0}, %s)"
                ).format(_table(name)),
                [json.dumps(tables[name])],
            )
        _check_market(connection)
    return count_days(tables)


def _check_market(connection: psycopg.Connection) -> None:
    try:
        missing = [level for (level,) in connection.execute(WITHOUT_MARKET)]
    except psycopg.errors.UndefinedTable:
        raise BadCopyError("this database has no prices or bots: run their jobs first") from None
    if missing:
        raise BadCopyError(f"this database has not the prices or bots of the levels {missing}")


def main(what: str, *values: str) -> None:
    if what == "check":
        print(f"Good copy with {check_copy(Path(values[0]))} saved days")
        return
    endpoint, path = values
    with open_database(WorkspaceClient(), endpoint) as connection:
        if what == "copy":
            copy_progress(connection, Path(path))
        elif what == "bring_back":
            print(f"Brought back {bring_back(connection, Path(path))} saved days")
        else:
            raise ValueError(what)


if __name__ == "__main__":
    main(*sys.argv[1:])
