"""The buttons of the long chart: how much a stock changed in a week, a month, a year and so on."""

from bisect import bisect_right
from calendar import monthrange
from collections.abc import Sequence
from datetime import date
from fractions import Fraction

from stock_engine.rounding import round_half_away

from stock_app.strict import Strict

WEEK = 5
MONTHS = {"1M": 1, "3M": 3, "1Y": 12, "5Y": 60}


class Button(Strict):
    """`start` is the place of the first price. `change` is in hundredths of a percent."""

    name: str
    start: int
    change: int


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
