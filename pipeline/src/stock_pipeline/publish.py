"""The gate: only complete and checked data reaches the game, all at once or not at all.

Every version stays in the game's database under its own name, a fingerprint of its rows. One
row says which version is live. The game reads that row first, so it never sees a mix.
"""

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, NamedTuple

import psycopg
from psycopg import sql
from psycopg.pq import TransactionStatus

from stock_pipeline.checks import CHECKS

Rows = Sequence[Sequence[Any]]
Tables = Mapping[str, Rows]
# The name of every check, and how many rows are bad
Results = Sequence[tuple[str, int | None]]

# The columns of every table, without the version. The first one is always the level.
COLUMNS = {
    "levels": ("level", "slot", "stock", "name", "first_date", "last_date"),
    "level_prices": ("level", "slot", "day", "date", "cents", "volume"),
    "level_clues": (
        "level",
        "slot",
        "day",
        "trend",
        "low",
        "high",
        "activity",
        "risk",
        "risk_word",
    ),
    "perfect_answers": ("level", "round_id", "limit", "engine", "total"),
    "perfect_orders": ("level", "day", "slot", "side", "shares"),
}
TABLES = tuple(COLUMNS)

CREATE = """
CREATE SCHEMA IF NOT EXISTS market;
CREATE TABLE IF NOT EXISTS market.versions (
    version text PRIMARY KEY,
    saved_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS market.live (
    only_row boolean PRIMARY KEY DEFAULT true CHECK (only_row),
    version text REFERENCES market.versions,
    -- Goes up with every change, so going back to an old version is a change too.
    changes bigint NOT NULL DEFAULT 0
);
INSERT INTO market.live (version) VALUES (NULL) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS market.levels (
    version text NOT NULL REFERENCES market.versions,
    level integer NOT NULL, slot text NOT NULL, stock text NOT NULL, name text NOT NULL,
    first_date date NOT NULL, last_date date NOT NULL,
    PRIMARY KEY (version, level, slot)
);
CREATE TABLE IF NOT EXISTS market.level_prices (
    version text NOT NULL REFERENCES market.versions,
    level integer NOT NULL, slot text NOT NULL, day integer NOT NULL, date date NOT NULL,
    cents integer NOT NULL, volume bigint NOT NULL,
    PRIMARY KEY (version, level, slot, day)
);
CREATE TABLE IF NOT EXISTS market.level_clues (
    version text NOT NULL REFERENCES market.versions,
    level integer NOT NULL, slot text NOT NULL, day integer NOT NULL,
    trend bigint NOT NULL, low integer NOT NULL, high integer NOT NULL,
    activity bigint, risk bigint NOT NULL, risk_word text NOT NULL,
    PRIMARY KEY (version, level, slot, day)
);
CREATE TABLE IF NOT EXISTS market.perfect_answers (
    version text NOT NULL REFERENCES market.versions,
    level integer NOT NULL, round_id text NOT NULL, "limit" integer NOT NULL,
    engine text NOT NULL, total integer NOT NULL,
    PRIMARY KEY (version, level)
);
CREATE TABLE IF NOT EXISTS market.perfect_orders (
    version text NOT NULL REFERENCES market.versions,
    level integer NOT NULL, day integer NOT NULL, slot text, side text NOT NULL,
    shares integer NOT NULL
);
-- A day without an order has no slot. Two of those on one day are double too.
CREATE UNIQUE INDEX IF NOT EXISTS perfect_orders_once
    ON market.perfect_orders (version, level, day, coalesce(slot, ''));
"""


class GateError(Exception):
    """The new data stays out, and the game keeps what it has. It never shows a price."""


def set_up(connection: psycopg.Connection) -> None:
    with connection.transaction():
        connection.execute(CREATE)


def let_read(connection: psycopg.Connection, reader: str) -> None:
    """The app may read the prices, and change nothing. New rows need no new right."""
    who = sql.Identifier(reader)
    with connection.transaction():
        connection.execute(sql.SQL("GRANT USAGE ON SCHEMA market TO {}").format(who))
        connection.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA market TO {}").format(who))


class Live(NamedTuple):
    """The version that the game shows, and how often it was changed."""

    version: str | None
    changes: int


def live(connection: psycopg.Connection, *, lock: bool = False) -> Live:
    """With `lock`, other jobs wait until this change is finished."""
    question = "SELECT version, changes FROM market.live" + (" FOR UPDATE" if lock else "")
    row = connection.execute(question).fetchone()
    if row is None:
        raise GateError("the database is not set up")
    return Live(*row)


def version_of(tables: Tables) -> str:
    """The same rows always give the same name, in any order."""
    content = hashlib.sha256()
    for name in TABLES:
        content.update(f"{name}\n".encode())
        for line in sorted(json.dumps(list(row), default=str) for row in tables[name]):
            content.update(f"{line}\n".encode())
    return content.hexdigest()


def publish(
    connection: psycopg.Connection,
    tables: Tables,
    results: Results,
    approved: str,
    expected: Live,
) -> Live:
    """Save the tables as a version and make it live.

    `approved` is the fingerprint of the correct rows, calculated before by another program.
    `expected` is what was live when this job started: if it changed since then, this job is too
    late.
    """
    if connection.info.transaction_status is not TransactionStatus.IDLE:
        raise GateError("another change is still open on this connection")
    check_results(results)
    _check_complete(tables)
    version = version_of(tables)
    if version != approved:
        raise GateError("these are not the approved rows")
    try:
        with connection.transaction():
            now = live(connection, lock=True)
            if now != expected:
                raise GateError("another job changed the live version")
            if _count_levels(connection, now.version) > len({row[0] for row in tables["levels"]}):
                raise GateError("this version has fewer levels than the live one")
            new = connection.execute(
                "INSERT INTO market.versions (version) VALUES (%s) ON CONFLICT DO NOTHING",
                [version],
            ).rowcount
            if new:
                for name in TABLES:
                    copy_rows(connection, name, version, tables[name])
            if version_of({name: _read(connection, name, version) for name in TABLES}) != version:
                raise GateError("the saved rows are not the same as the checked rows")
            if now.version != version:
                connection.execute(
                    "UPDATE market.live SET version = %s, changes = changes + 1", [version]
                )
            return live(connection)
    except psycopg.Error as problem:
        # The message of the database can have a whole row in it, with the price.
        raise GateError(f"the database refused: {type(problem).__name__}") from None


def _count_levels(connection: psycopg.Connection, version: str | None) -> int:
    question = "SELECT count(DISTINCT level) FROM market.levels WHERE version = %s"
    row = connection.execute(question, [version]).fetchone()
    return row[0] if row else 0


def check_results(results: Results) -> None:
    """Every check must be there exactly once, with 0 bad rows."""
    names = [name for name, _ in results]
    missing = sorted(set(CHECKS) - set(names))
    twice = sorted(name for name in CHECKS if names.count(name) > 1)
    # Only counted: we don't know what is in a name that is not ours.
    unknown = sum(name not in CHECKS for name in names)
    failed = sorted({name for name, bad in results if name in CHECKS and bad != 0})
    if missing or twice or unknown or failed:
        raise GateError(
            f"checks failed: {failed}, missing: {missing}, twice: {twice}, {unknown} not expected"
        )


def _check_complete(tables: Tables) -> None:
    for name in TABLES:
        if not tables.get(name):
            raise GateError(f"{name} is empty or missing")
    levels = {row[0] for row in tables["levels"]}
    for name in TABLES:
        if {row[0] for row in tables[name]} != levels:
            raise GateError(f"{name} doesn't have the same levels as the list of levels")


def _names(name: str) -> tuple[sql.Identifier, sql.Composed]:
    return sql.Identifier("market", name), sql.SQL(", ").join(map(sql.Identifier, COLUMNS[name]))


def copy_rows(
    connection: psycopg.Connection, name: str, version: str, rows: Iterable[Sequence[Any]]
) -> None:
    question = sql.SQL("COPY {} (version, {}) FROM STDIN").format(*_names(name))
    with connection.cursor() as cursor, cursor.copy(question) as copy:
        for row in rows:
            copy.write_row((version, *row))


def _read(connection: psycopg.Connection, name: str, version: str) -> list[tuple[Any, ...]]:
    table, columns = _names(name)
    question = sql.SQL("SELECT {} FROM {} WHERE version = %s").format(columns, table)
    return connection.execute(question, [version]).fetchall()
