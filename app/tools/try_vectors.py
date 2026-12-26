"""A small try-out of the vector search: does pgvector work here, and does it find the right ones?

The same check runs on the Mac, on GitHub and on Databricks. All moments are made up.
It uses its own schema and removes it at the end, so it never touches the game.
"""

import random
from collections.abc import Sequence
from datetime import date, timedelta
from time import perf_counter
from typing import NamedTuple

import psycopg

SCHEMA = "vector_try_out"
CLOSEST = 3
TODAY = date(2015, 6, 1)


class Moment(NamedTuple):
    """`kinds` is the filter, for example the kinds of the hints. `numbers` is the vector."""

    name: str
    kinds: str
    ended: date
    numbers: tuple[float, ...]


class Question(NamedTuple):
    """`today` is the date in the game: only moments that ended before it may be found."""

    kinds: str
    today: date
    numbers: tuple[float, ...]


OLD = date(2010, 1, 4)
MOMENTS = [
    Moment("same", "week calm", OLD, (-2, 1, 0)),
    Moment("near", "week calm", OLD, (-2, 2, 0)),
    Moment("tie b", "week calm", OLD, (-2, 1, 3)),
    Moment("tie a", "week calm", OLD, (1, 1, 0)),
    Moment("far", "week calm", OLD, (9, 9, 9)),
    Moment("other hints", "month busy", OLD, (-2, 1, 0)),
    Moment("other hints too", "month busy", OLD, (5, 5, 5)),
    Moment("ends today", "week calm", TODAY, (-2, 1, 0)),
    Moment("still to come", "week calm", TODAY + timedelta(days=90), (-2, 1, 0)),
    Moment("yesterday", "today high", TODAY - timedelta(days=1), (0, 0, 0)),
]

# First what must fit, then the distance. The name decides between equal distances.
SEARCH = f"""
SELECT name FROM {SCHEMA}.moments WHERE kinds = %s AND ended < %s
ORDER BY numbers <-> %s::vector, name LIMIT {CLOSEST}
"""


def search(connection: psycopg.Connection, asked: Question) -> list[str]:
    where = [asked.kinds, asked.today, _text(asked.numbers)]
    return [name for (name,) in connection.execute(SEARCH, where)]


def by_hand(moments: Sequence[Moment], asked: Question) -> list[str]:
    """The judge: the same search in plain Python, without any database."""
    fits = [one for one in moments if one.kinds == asked.kinds and one.ended < asked.today]

    def distance(one: Moment) -> float:
        return sum((a - b) ** 2 for a, b in zip(one.numbers, asked.numbers, strict=True))

    return [one.name for one in sorted(fits, key=lambda one: (distance(one), one.name))[:CLOSEST]]


def fill(connection: psycopg.Connection, moments: Sequence[Moment]) -> None:
    """A fresh table. Every vector must have the same length, or the database refuses it."""
    size = len(moments[0].numbers)
    connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
    connection.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
    connection.execute(f"CREATE SCHEMA {SCHEMA}")
    connection.execute(
        f"CREATE TABLE {SCHEMA}.moments (name text PRIMARY KEY, kinds text NOT NULL,"
        f" ended date NOT NULL, numbers vector({size}) NOT NULL)"
    )
    with connection.cursor() as cursor:
        cursor.executemany(
            f"INSERT INTO {SCHEMA}.moments VALUES (%s, %s, %s, %s::vector)",
            [(one.name, one.kinds, one.ended, _text(one.numbers)) for one in moments],
        )


def many_moments(count: int, dice: random.Random) -> list[Moment]:
    """As big as a real library, with seven numbers like the seven kinds of hints."""
    return [
        Moment(
            f"moment {n:05}",
            dice.choice(("week calm", "month busy", "today high")),
            OLD + timedelta(days=dice.randrange(4_000)),
            tuple(round(dice.gauss(0, 1), 2) for _ in range(7)),
        )
        for n in range(count)
    ]


def slowest(connection: psycopg.Connection, questions: Sequence[Question]) -> float:
    """In milliseconds, with the way to the database and back."""
    times = []
    for asked in questions:
        start = perf_counter()
        search(connection, asked)
        times.append(1_000 * (perf_counter() - start))
    return max(times)


def clean(connection: psycopg.Connection) -> None:
    connection.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")


def _text(numbers: Sequence[float]) -> str:
    return "[" + ",".join(map(str, numbers)) + "]"
