"""The gate: only complete and checked data reaches the game, all at once or not at all.

Every version stays in the game's database under its own name, a fingerprint of its rows. One
row says which version is live. The game reads that row first, so it never sees a mix.
"""

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import psycopg
from psycopg import sql
from psycopg.pq import TransactionStatus

from stock_pipeline.checks import CHECKS

Rows = Sequence[Sequence[Any]]
Tables = Mapping[str, Rows]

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
    version text REFERENCES market.versions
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
    trend integer NOT NULL, low integer NOT NULL, high integer NOT NULL,
    activity bigint, risk integer NOT NULL, risk_word text NOT NULL,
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


def live_version(connection: psycopg.Connection) -> str | None:
    row = connection.execute("SELECT version FROM market.live").fetchone()
    if row is None:
        raise GateError("the database is not set up")
    return row[0]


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
    results: Mapping[str, int],
    expected: str | None,
) -> str:
    """Save the tables as a version and make it live. Returns the version.

    `results` has the number of bad rows for every check. `expected` is the version that was
    live when this job started: if it changed since then, this job is too late.
    """
    if connection.info.transaction_status is not TransactionStatus.IDLE:
        raise GateError("another change is still open on this connection")
    _check_results(results)
    _check_complete(tables)
    version = version_of(tables)
    try:
        with connection.transaction():
            # Other jobs wait here until this one is finished.
            row = connection.execute("SELECT version FROM market.live FOR UPDATE").fetchone()
            if row is None or row[0] != expected:
                raise GateError("another job changed the live version")
            new = connection.execute(
                "INSERT INTO market.versions (version) VALUES (%s) ON CONFLICT DO NOTHING",
                [version],
            ).rowcount
            if new:
                for name in TABLES:
                    copy_rows(connection, name, version, tables[name])
            if version_of({name: _read(connection, name, version) for name in TABLES}) != version:
                raise GateError("the saved rows are not the same as the checked rows")
            connection.execute("UPDATE market.live SET version = %s", [version])
    except psycopg.Error as problem:
        # The message of the database can have a whole row in it, with the price.
        raise GateError(f"the database refused: {type(problem).__name__}") from None
    return version


def _check_results(results: Mapping[str, int]) -> None:
    missing = sorted(set(CHECKS) - set(results))
    unknown = sorted(set(results) - set(CHECKS))
    failed = sorted(name for name in CHECKS if name in results and results[name] != 0)
    if missing or unknown or failed:
        raise GateError(f"checks failed: {failed}, missing: {missing}, unknown: {unknown}")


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
