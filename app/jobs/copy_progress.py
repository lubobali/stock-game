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
from collections import defaultdict
from collections.abc import Set
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from databricks.sdk import WorkspaceClient
from lakebase import open_database
from psycopg import sql

# In this order they can be filled again: a day needs its level, and a level needs its player.
TABLES = ("players", "level_starts", "days", "level_results")
DAYS = 29  # Day 30 has no orders, so it is not saved.
START_CASH = 1_000_000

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

Tables = dict[str, list[dict]]


class BadCopyError(Exception):
    """This copy must not be used."""


def count_days(content: bytes) -> int:
    """Count the saved days. All tables must fit together, without a hole."""
    tables: Tables = json.loads(content)
    if tuple(tables) != TABLES:
        raise BadCopyError(f"wrong tables: {', '.join(tables)}")
    days = defaultdict(list)
    for row in tables["days"]:
        days[_level(row)].append(row["day"])
    for (_, game, level), found in days.items():
        if sorted(found) != list(range(1, len(found) + 1)):
            raise BadCopyError(f"missing day in game {game}, level {level}: {sorted(found)}")
    started = {_level(row) for row in tables["level_starts"]}
    if not days.keys() <= started:
        raise BadCopyError("days of a level that was never started")
    if not {player for player, _, _ in started} <= {row["player"] for row in tables["players"]}:
        raise BadCopyError("a level of an unknown player")
    full = {level for level, found in days.items() if len(found) == DAYS}
    results = {_level(row): row["total"] for row in tables["level_results"]}
    if not full <= results.keys() <= started:
        raise BadCopyError("the results do not fit to the levels")
    for level in results.keys() - full:
        # The danger line ends a level early, but only with a loss.
        if level not in days or results[level] >= START_CASH:
            raise BadCopyError(f"level {level[2]} has a result too early")
    _check_order(tables["level_starts"], results.keys())
    return len(tables["days"])


def _check_order(starts: list[dict], finished: Set[tuple[str, int, int]]) -> None:
    """Every level needs the end of the one before, and a new game the end of the old one.

    A copy from before there were new games has no `step`: there it is the level.
    """
    games = defaultdict(dict)
    for row in starts:
        games[row["player"], row["game"]][row.get("step") or row["level"]] = _level(row)
    for (player, game), levels in games.items():
        if sorted(levels) != list(range(1, len(levels) + 1)):
            raise BadCopyError(f"missing level in game {game}: {sorted(levels)}")
        for step in range(1, len(levels)):
            if levels[step] not in finished:
                raise BadCopyError(f"level {step + 1} was started before level {step} was finished")
        before = games.get((player, game - 1))
        if game > 1 and (before is None or before[len(before)] not in finished):
            raise BadCopyError(f"game {game} was started before game {game - 1} was over")


def _level(row: dict) -> tuple[str, int, int]:
    return row["player"], row["game"], row["level"]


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
    count_days(content)
    return content


def check_copy(file: Path) -> int:
    """How many saved days are in this copy?"""
    return count_days(read_copy(file))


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
    count_days(content)
    file.with_suffix(".sha256").write_text(f"{fingerprint}  {file.name}\n")
    print(f"Copied and checked {check_copy(file)} saved days: {file}")
    return file


def bring_back(connection: psycopg.Connection, file: Path) -> int:
    """All tables or none. It never writes over a saved game.

    The jobs for the prices and the AI results must have run before: a game needs its own versions.
    """
    content = read_copy(file)
    tables: Tables = json.loads(content)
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
        connection.execute("UPDATE game.level_starts SET step = level WHERE step IS NULL")
        _check_market(connection)
    return count_days(content)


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
