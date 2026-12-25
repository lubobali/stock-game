"""The gate for the prices: only complete and checked data reaches the game, all at once."""

from collections.abc import Sequence

import psycopg
from psycopg import sql

from stock_pipeline import history
from stock_pipeline.checks import CHECKS
from stock_pipeline.fingerprint import COLUMNS, TABLES, Tables, version_of
from stock_pipeline.shelf import GateError, Live, Shelf, live_on, save

MARKET = Shelf(COLUMNS, versions="versions", live="live")

# The name of every check, and how many rows are bad
Results = Sequence[tuple[str, int | None]]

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


def set_up(connection: psycopg.Connection) -> None:
    with connection.transaction():
        connection.execute(CREATE)
        connection.execute(history.CREATE)


def let_read(connection: psycopg.Connection, reader: str) -> None:
    """The app may read the prices, and change nothing. New rows need no new right."""
    who = sql.Identifier(reader)
    with connection.transaction():
        connection.execute(sql.SQL("GRANT USAGE ON SCHEMA market TO {}").format(who))
        connection.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA market TO {}").format(who))


def live(connection: psycopg.Connection) -> Live:
    return live_on(connection, MARKET)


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
    check_results(results)
    _check_complete(tables)
    if version_of(tables) != approved:
        raise GateError("these are not the approved rows")

    def not_fewer(now: Live) -> None:
        if _count_levels(connection, now.version) > len({row[0] for row in tables["levels"]}):
            raise GateError("this version has fewer levels than the live one")

    return save(connection, MARKET, tables, expected, not_fewer)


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
