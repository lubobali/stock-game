"""A similar moment from the past, after a right answer of the Joker's question.

It is chosen by its numbers only, never because it went well. Nothing from today or later in the
game is read, and none of the five stocks of the level can come, so nobody takes it as a tip.
"""

import logging
from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

import psycopg

from stock_app.cards import Kind
from stock_app.checked import Fact
from stock_app.facts import Facts, read_facts
from stock_app.library import AFTER, BEFORE, CLOSE, direction, vector
from stock_app.position import Position
from stock_app.question import MOVES, Question
from stock_app.strict import Strict
from stock_app.words import similar, way_of

log = logging.getLogger(__name__)

# First what must fit, then the distance. It is rounded, so equal ones are really equal: then the
# older one comes.
SEARCH = """
SELECT stock, name, date, ended, after, ARRAY[today, week, month, year, calm, high, busy],
    round((numbers <-> %(asked)s::vector)::numeric, 3) AS away
FROM market.examples
WHERE prices = %(prices)s AND ended < %(today)s AND directions @> %(ways)s
    AND stock NOT IN (
        SELECT stock FROM market.levels WHERE version = %(prices)s AND level = %(level)s
    )
ORDER BY away, date, stock LIMIT 1
"""
TODAY = """
SELECT DISTINCT date FROM market.level_prices WHERE version = %s AND level = %s AND day = %s
"""
CHART = """
SELECT price.date, price.cents FROM market.price_history AS price
JOIN market.history_of AS link ON link.history = price.version
WHERE link.prices = %s AND price.stock = %s AND price.date <= %s
ORDER BY price.date DESC LIMIT %s
"""


class Found(NamedTuple):
    """`after` is what happened in the 10 days after `date`, in tenths of a percent."""

    stock: str
    name: str
    date: date
    ended: date
    after: int
    facts: Facts


class Example(Strict):
    """What the page shows. The day of the example is in the middle of its prices."""

    name: str
    date: date
    after: int
    dates: list[date]
    prices: list[int]
    text: str


def find(
    connection: psycopg.Connection, now: Position, slot: str, day: int, same_way: Sequence[str]
) -> Found | None:
    """The most similar example for this stock on this day of the level. None: nothing is close.

    `same_way` are the moves that must go in the same direction.
    """
    prices, level = now.versions.prices, now.level
    if not 1 <= day <= now.day:
        raise ValueError("this day has not come yet")
    asked = read_facts(connection, prices, level, day)[slot]
    if None in asked:
        return None
    [(today,)] = connection.execute(TODAY, [prices, level, day]).fetchall()
    where = {
        "asked": vector(asked),
        "prices": prices,
        "level": level,
        "today": today,
        "ways": [direction(name, getattr(asked, name)) for name in same_way],
    }
    try:
        # Its own small transaction: a missing table must not break the one of a click.
        with connection.transaction():
            row = connection.execute(SEARCH, where).fetchone()
    except psycopg.errors.UndefinedTable:
        log.warning("there is no library of examples")
        return None
    if row is None or row[-1] > CLOSE:
        return None
    *start, facts, _ = row
    return Found(*start, Facts(*facts))


# For the cards. An example can only be similar in the numbers of the library.
LOOKS_AT: dict[Kind, list[str]] = {
    "price chart": ["month"],
    "percent return": ["month"],
    "volatility": ["today", "calm"],
    "bounce": ["month", "week"],
    "pullback": ["month", "week"],
    "uptrend": ["month", "year"],
    "concentration": ["today"],
    "52-week low": ["week"],
    "diversification": ["month"],
    "weekly return": ["week"],
}


def numbers_of(question: Question) -> list[str]:
    """What the example is about: the hints. For my own money it is the move of today."""
    if question.card:
        return LOOKS_AT[question.card.kind]
    return ["today" if clue.number == "mine" else clue.number for clue in question.clues]


class Moment(NamedTuple):
    """An example, and the stock of the player that it is similar to. `names` are the numbers."""

    found: Found
    stock: str
    now: Facts
    names: list[str]

    @property
    def after(self) -> list[Fact]:
        """What happened next, for the check of an AI text. Empty if the price was the same."""
        return [way_of(self.found.name, self.found.after, "after")] if self.found.after else []


def moment_on(connection: psycopg.Connection, now: Position, day: int) -> Moment | None:
    """For the question of this day. It must be answered right, or it would show the answer."""
    question = solved_on(now, day)
    names = numbers_of(question)
    found = find(connection, now, question.answer, day, [name for name in names if name in MOVES])
    if found is None:
        return None
    asked = read_facts(connection, now.versions.prices, now.level, day)[question.answer]
    return Moment(found, name_of(connection, now, question.answer), asked, names)


def show_example(connection: psycopg.Connection, now: Position, day: int) -> Example | None:
    moment = moment_on(connection, now, day)
    if moment is None:
        return None
    found, stock, asked, names = moment
    where = [now.versions.prices, found.stock, found.ended, BEFORE + 1 + AFTER]
    dates, prices = zip(*reversed(connection.execute(CHART, where).fetchall()), strict=True)
    return Example(
        name=found.name,
        date=found.date,
        after=found.after,
        dates=list(dates),
        prices=list(prices),
        text=similar(found.name, found.facts, stock, asked, names),
    )


def solved_on(now: Position, day: int) -> Question:
    for asked in now.asked:
        if asked.day == day and asked.given == asked.question.answer:
            return asked.question
    raise LookupError("no question of this day is solved")


def name_of(connection: psycopg.Connection, now: Position, slot: str) -> str:
    asked = "SELECT name FROM market.levels WHERE version = %s AND level = %s AND slot = %s"
    [(name,)] = connection.execute(asked, [now.versions.prices, now.level, slot]).fetchall()
    return name
