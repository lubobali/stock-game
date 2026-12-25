"""The older prices of a level, as an AI gets them: without any date.

It gets only the days up to today, so it can't know the future. Daily prices of the last weeks are
in the level itself. Before them comes one price per week, and before the last year one per month.
"""

from bisect import bisect_right
from calendar import monthrange
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

from stock_engine.rounding import round_half_away

YEAR = 252
WEEK = 5
MONTHS = {"1M": 1, "3M": 3, "1Y": 12, "5Y": 60}
CHANGES = ("1W", *MONTHS, "MAX")

Row = tuple[int, ...]


@dataclass(frozen=True)
class Past:
    """Prices are in cents, one row for a week or a month, with one price for each stock."""

    weekly: tuple[Row, ...]
    monthly: tuple[Row, ...]
    changes: tuple[tuple[int | None, ...], ...]
    """For each stock the changes up to today, like CHANGES, in hundredths of a percent."""


def past_on(days: Sequence[date], rows: Sequence[Row], daily: int = 31, year: int = YEAR) -> Past:
    """The last day is today. `daily` is how many of the last days the AI sees one by one."""
    if len(days) != len(rows) or len(days) < max(daily, year):
        raise ValueError(f"the past needs {year} days")
    old, recent = len(days) - max(daily, year), len(days) - daily
    return Past(
        weekly=_last_of_each(days[old:recent], rows[old:recent], lambda d: d.isocalendar()[:2]),
        monthly=_last_of_each(days[:old], rows[:old], lambda d: (d.year, d.month)),
        changes=tuple(_changes(days, prices) for prices in zip(*rows, strict=True)),
    )


def back(today: date, months: int) -> date:
    """The same day some months ago, or the last day of that month if it is shorter."""
    year, month = divmod(today.year * 12 + today.month - 1 - months, 12)
    return date(year, month + 1, min(today.day, monthrange(year, month + 1)[1]))


def _last_of_each(
    days: Sequence[date], rows: Sequence[Row], part: Callable[[date], Hashable]
) -> tuple[Row, ...]:
    return tuple({part(day): row for day, row in zip(days, rows, strict=True)}.values())


def _changes(days: Sequence[date], cents: Sequence[int]) -> tuple[int | None, ...]:
    starts = [len(days) - 1 - WEEK]
    starts += [bisect_right(days, back(days[-1], months)) - 1 for months in MONTHS.values()]
    starts += [0]
    return tuple(None if at < 0 else _change(cents[at], cents[-1]) for at in starts)


def _change(old: int, new: int) -> int:
    return round_half_away(Fraction(10_000 * (new - old), old))
