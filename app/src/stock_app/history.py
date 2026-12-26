"""All prices of one stock, from the first saved day up to today in the game. Never a later one.

The question to the database stops at today's date, so no later price is even read.
"""

from bisect import bisect_right
from calendar import monthrange
from collections.abc import Sequence
from datetime import date
from fractions import Fraction
from typing import TYPE_CHECKING

import psycopg
from pydantic import BaseModel, ConfigDict
from stock_engine.rounding import round_half_away

if TYPE_CHECKING:  # game.py needs the numbers of this file
    from stock_app.game import Position

WEEK = 5
MONTHS = {"1M": 1, "3M": 3, "1Y": 12, "5Y": 60}

HISTORY = """
SELECT price.date, price.cents, price.volume
FROM market.levels AS level
JOIN market.history_of AS link ON link.prices = level.version
JOIN market.level_prices AS today USING (version, level, slot)
JOIN market.price_history AS price
    ON price.version = link.history AND price.stock = level.stock AND price.date <= today.date
WHERE level.version = %s AND level.level = %s AND level.slot = %s AND today.day = %s
ORDER BY price.date
"""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Button(Strict):
    """`start` is the place of the first price. `change` is in hundredths of a percent."""

    name: str
    start: int
    change: int


class History(Strict):
    level: int
    day: int
    slot: str
    dates: list[date]
    prices: list[int]
    volumes: list[int]
    buttons: list[Button]


def show_history(connection: psycopg.Connection, now: "Position", slot: str) -> History:
    if now.finished:
        raise ValueError("this level is over")
    where = [now.versions.prices, now.level, slot, now.day]
    rows = connection.execute(HISTORY, where).fetchall()
    dates, prices, volumes = ([row[column] for row in rows] for column in range(3))
    if not rows or prices[-1] != now.round.prices_on(now.day)[slot]:
        raise LookupError(f"level {now.level} has another history")
    return History(
        level=now.step,
        day=now.day,
        slot=slot,
        dates=dates,
        prices=prices,
        volumes=volumes,
        buttons=buttons_on(dates, prices),
    )


def buttons_on(dates: Sequence[date], prices: Sequence[int]) -> list[Button]:
    """A button is left out if the history is too short for it. The AI bots get the same numbers."""
    starts = {"1W": len(dates) - 1 - WEEK}
    for name, months in MONTHS.items():
        starts[name] = bisect_right(dates, _back(dates[-1], months)) - 1
    starts["MAX"] = 0
    return [
        Button(name=name, start=start, change=change(prices[start], prices[-1]))
        for name, start in starts.items()
        if start >= 0
    ]


def _back(today: date, months: int) -> date:
    """The same day some months ago, or the last day of that month if it is shorter."""
    year, month = divmod(today.year * 12 + today.month - 1 - months, 12)
    return date(year, month + 1, min(today.day, monthrange(year, month + 1)[1]))


def change(old: int, new: int) -> int:
    """In hundredths of a percent."""
    return round_half_away(Fraction(10_000 * (new - old), old))
