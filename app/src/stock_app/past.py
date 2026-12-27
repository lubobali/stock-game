"""The prices of the five stocks that the ten questions use, in cents. Never a later one."""

from collections.abc import Sequence
from datetime import date
from fractions import Fraction
from typing import NamedTuple

import psycopg

from stock_app.buttons import WEEK, buttons_on
from stock_app.facts import DAYS_BACK, tenths
from stock_app.market import SLOTS

PRICES = """
SELECT level.slot, level.stock, clue.risk,
    array_agg(price.date ORDER BY price.date), array_agg(price.cents ORDER BY price.date)
FROM market.levels AS level
JOIN market.history_of AS link ON link.prices = level.version
JOIN market.level_prices AS today USING (version, level, slot)
JOIN market.level_clues AS clue USING (version, level, slot, day)
JOIN market.price_history AS price ON price.version = link.history AND price.stock = level.stock
    AND price.date BETWEEN today.date - %s::integer AND today.date
WHERE level.version = %s AND level.level = %s AND today.day = %s
GROUP BY level.slot, level.stock, clue.risk ORDER BY level.slot
"""
NAMES = "SELECT DISTINCT stock, name FROM market.levels WHERE version = %s"


class Chart(NamedTuple):
    """The last 3 months. `marks` are the places of 3 months ago, 1 month ago and today."""

    dates: tuple[date, ...]
    prices: tuple[int, ...]
    marks: tuple[int, int, int]


class Past(NamedTuple):
    """None: the history is too short.

    `low` is the lowest price of the last 12 months, `last` the last 6 days with today, and `calm`
    how much it moves on a usual day, in tenths of a percent.
    """

    stock: str
    now: int
    week: int | None
    month: int | None
    quarter: int | None
    year: int | None
    low: int | None
    last: tuple[int, ...]
    calm: int
    chart: Chart | None


def read_past(
    connection: psycopg.Connection, version: str, level: int, day: int
) -> dict[str, Past]:
    rows = connection.execute(PRICES, [DAYS_BACK, version, level, day]).fetchall()
    if tuple(row[0] for row in rows) != SLOTS:
        raise LookupError(f"level {level} is not complete")
    return {slot: _past_of(*row) for slot, *row in rows}


def read_names(connection: psycopg.Connection, version: str) -> dict[str, str]:
    """The names of all companies of the game."""
    return dict(connection.execute(NAMES, [version]).fetchall())


def _past_of(stock: str, risk: int, dates: Sequence[date], prices: Sequence[int]) -> Past:
    start = {button.name: button.start for button in buttons_on(dates, prices)}
    then = {button: prices[place] for button, place in start.items()}
    chart = None
    if "3M" in start:
        first, end = start["3M"], len(prices) - 1
        marks = (0, start["1M"] - first, end - first)
        chart = Chart(tuple(dates[first:]), tuple(prices[first:]), marks)
    return Past(
        stock=stock,
        now=prices[-1],
        week=then.get("1W"),
        month=then.get("1M"),
        quarter=then.get("3M"),
        year=then.get("1Y"),
        low=min(prices[start["1Y"] :]) if "1Y" in start else None,
        last=tuple(prices[-1 - WEEK :]),
        calm=tenths(Fraction(risk, 100)),
        chart=chart,
    )
