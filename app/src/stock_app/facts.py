"""The numbers of the five stocks that a question of the Joker may use. All are in tenths.

They are rounded once, here. The page shows exactly these numbers, so a player who reads them well
always finds the answer. No later price is even read.
"""

from collections.abc import Sequence
from datetime import date
from fractions import Fraction
from typing import NamedTuple

import psycopg
from stock_engine.rounding import round_half_away

from stock_app.buttons import buttons_on
from stock_app.market import SLOTS

# A little more than a year, for the longest button that is used here.
DAYS_BACK = 400

NUMBERS = """
SELECT level.slot, array_agg(price.date ORDER BY price.date),
    array_agg(price.cents ORDER BY price.date), clue.high, clue.activity, clue.risk
FROM market.levels AS level
JOIN market.history_of AS link ON link.prices = level.version
JOIN market.level_prices AS today USING (version, level, slot)
JOIN market.level_clues AS clue USING (version, level, slot, day)
JOIN market.price_history AS price ON price.version = link.history AND price.stock = level.stock
    AND price.date BETWEEN today.date - %s::integer AND today.date
WHERE level.version = %s AND level.level = %s AND today.day = %s
GROUP BY level.slot, clue.high, clue.activity, clue.risk ORDER BY level.slot
"""


class Facts(NamedTuple):
    """The first four are changes in percent. None: the history is too short, or no volume.

    `calm` is the percent it moves on a normal day, `high` the percent below the highest price of
    the last year, and `busy` how many times the usual number of shares was traded today.
    """

    today: int
    week: int | None
    month: int | None
    year: int | None
    calm: int
    high: int
    busy: int | None


def read_facts(
    connection: psycopg.Connection, version: str, level: int, day: int
) -> dict[str, Facts]:
    rows = connection.execute(NUMBERS, [DAYS_BACK, version, level, day]).fetchall()
    if tuple(row[0] for row in rows) != SLOTS:
        raise LookupError(f"level {level} is not complete")
    return {slot: facts_of(*numbers) for slot, *numbers in rows}


def facts_of(
    dates: Sequence[date], prices: Sequence[int], high: int, activity: int | None, risk: int
) -> Facts:
    """`dates` and `prices` go back a little more than a year. The last three are saved clues."""
    now = prices[-1]
    then = {button.name: prices[button.start] for button in buttons_on(dates, prices)}
    return Facts(
        today=_change(prices[-2], now),
        week=_change(then["1W"], now) if "1W" in then else None,
        month=_change(then["1M"], now) if "1M" in then else None,
        year=_change(then["1Y"], now) if "1Y" in then else None,
        calm=_tenths(Fraction(risk, 100)),
        high=_tenths(Fraction(100 * (high - now), high)),
        busy=None if activity is None else _tenths(Fraction(activity, 100)),
    )


def _change(old: int, new: int) -> int:
    return _tenths(Fraction(100 * (new - old), old))


def _tenths(exact: Fraction) -> int:
    return round_half_away(exact * 10)
