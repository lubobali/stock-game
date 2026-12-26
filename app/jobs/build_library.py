"""Make the library of old examples from the prices that are live in the game's database.

build_library.py CODE_FOLDER ENDPOINT APP      APP may read the examples afterwards

No example has a day of a set that people play, not even in its picture. All examples are saved at
once, or nothing changes. The output has only counts and never a price.
"""

import sys
from collections.abc import Iterator, Sequence
from datetime import date, timedelta
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

if __name__ == "__main__":
    sys.path[:0] = [
        str(Path(sys.argv[1]) / folder) for folder in ("app/src", "app/jobs", "engine/src")
    ]

import psycopg
from psycopg import sql
from stock_engine.rounding import round_half_away

from stock_app.facts import DAYS_BACK, Facts, facts_of
from stock_app.library import AFTER, BEFORE, direction, vector

YEAR = 252
MONTH = 30
MOVES = ("today", "week", "month", "year")

CREATE = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS market.examples (
    prices text NOT NULL REFERENCES market.versions,
    stock text NOT NULL, name text NOT NULL,
    date date NOT NULL, ended date NOT NULL CHECK (ended > date),
    today integer NOT NULL, week integer NOT NULL, month integer NOT NULL, year integer NOT NULL,
    calm integer NOT NULL, high integer NOT NULL, busy integer NOT NULL,
    after integer NOT NULL,
    directions text[] NOT NULL,
    numbers vector(7) NOT NULL,
    PRIMARY KEY (prices, stock, date)
);
"""
LIVE = """
SELECT live.version, link.history FROM market.live
JOIN market.history_of AS link ON link.prices = live.version
"""
NAMES = "SELECT DISTINCT stock, name FROM market.levels WHERE version = %s ORDER BY stock"
PLAYED = """
SELECT DISTINCT date FROM market.level_prices WHERE version = %s AND day BETWEEN 1 AND 30
"""
PRICES = """
SELECT date, cents, volume FROM market.price_history
WHERE version = %s AND stock = %s ORDER BY date
"""


class Example(NamedTuple):
    """`after` is the change of the next 10 trading days, in tenths of a percent."""

    date: date
    ended: date
    facts: Facts
    after: int


def examples_of(rows: Sequence[tuple[date, int, int]], played: set[date]) -> Iterator[Example]:
    """All examples of one stock. `rows` has its date, price and volume of every trading day."""
    dates = [row[0] for row in rows]
    for at in range(YEAR, len(rows) - AFTER):
        if played.isdisjoint(dates[at - BEFORE : at + AFTER + 1]):
            facts = facts_on(rows, at)
            if None not in facts:
                now, then = rows[at][1], rows[at + AFTER][1]
                after = round_half_away(Fraction(1000 * (then - now), now))
                yield Example(dates[at], dates[at + AFTER], facts, after)


def facts_on(rows: Sequence[tuple[date, int, int]], at: int) -> Facts:
    """The same seven numbers that the Joker uses, only from prices up to this day."""
    today = rows[at][0]
    first = at
    while first > 0 and rows[first - 1][0] >= today - timedelta(DAYS_BACK):
        first -= 1
    dates, prices, _ = zip(*rows[first : at + 1], strict=True)
    volumes = [volume for *_, volume in rows[at - MONTH : at + 1]]
    before = sum(volumes[:-1])
    changes = [Fraction(abs(new - old), old) for old, new in pairwise(prices[-MONTH - 1 :])]
    return facts_of(
        dates,
        prices,
        high=max(row[1] for row in rows[at + 1 - YEAR : at + 1]),
        activity=round_half_away(Fraction(100 * MONTH * volumes[-1], before)) if before else None,
        risk=round_half_away(10_000 * sum(changes, Fraction(0)) / MONTH),
    )


def build(connection: psycopg.Connection) -> int:
    """All or nothing. How many examples there are now."""
    with connection.transaction():
        connection.execute(CREATE)
        found = connection.execute(LIVE).fetchone()
        if found is None:
            raise LookupError("no prices are live")
        version, history = found
        played = {day for (day,) in connection.execute(PLAYED, [version])}
        connection.execute("DELETE FROM market.examples WHERE prices = %s", [version])
        count = 0
        for stock, name in connection.execute(NAMES, [version]).fetchall():
            rows = connection.execute(PRICES, [history, stock]).fetchall()
            with (
                connection.cursor() as cursor,
                cursor.copy("COPY market.examples FROM STDIN") as copy,
            ):
                for one in examples_of(rows, played):
                    ways = [direction(move, getattr(one.facts, move)) for move in MOVES]
                    numbers = (*one.facts, one.after, ways, vector(one.facts))
                    copy.write_row((version, stock, name, one.date, one.ended, *numbers))
                    count += 1
        if count == 0:
            raise LookupError("there is not one example")
    return count


def let_read(connection: psycopg.Connection, app: str) -> None:
    who = sql.Identifier(app)
    connection.execute(sql.SQL("GRANT SELECT ON market.examples TO {}").format(who))


def main(endpoint: str, app: str) -> None:
    from databricks.sdk import WorkspaceClient
    from lakebase import open_database

    with open_database(WorkspaceClient(), endpoint) as connection:
        print(build(connection), "examples")
        let_read(connection, app)


if __name__ == "__main__":
    try:
        main(*sys.argv[2:])
    except psycopg.Error as problem:
        # The message of the database can have a price in it, and it would go to the log.
        sys.exit(f"the database refused: {type(problem).__name__}")
