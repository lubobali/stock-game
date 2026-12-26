"""The hints of the Joker. They use only numbers that the page shows on that day.

Every hint fits 2 to 4 stocks, and all hints of a riddle together fit exactly one.
"""

from collections.abc import Mapping
from fractions import Fraction
from itertools import combinations, product
from typing import Literal, NamedTuple

import psycopg
from stock_engine.rounding import round_half_away

from stock_app.history import buttons_on, change
from stock_app.market import SLOTS

Kind = Literal["week", "calm", "today", "month", "high", "busy"]
Look = Literal["fell", "rose", "lowest", "highest"]
# The easy ones first.
KINDS: tuple[Kind, ...] = ("week", "calm", "today", "month", "high", "busy")
# Only these can fall or rise.
MOVES: tuple[Kind, ...] = ("week", "today", "month")

NUMBERS = """
SELECT price.slot, price.date, price.cents, clue.high, clue.activity, clue.risk
FROM market.level_prices AS price
LEFT JOIN market.level_clues AS clue USING (version, level, slot, day)
WHERE price.version = %s AND price.level = %s AND price.day <= %s
ORDER BY price.slot, price.day
"""


class Shown(NamedTuple):
    """The numbers of one stock, rounded like on the page.

    `week`, `today` and `month` are changes in hundredths of a percent. The others are in tenths:
    `calm` the percent it moves on a normal day, `high` the percent below the high of the last
    year, and `busy` how many times a normal day.
    """

    calm: int
    week: int
    today: int
    month: int
    high: int
    busy: int | None


class Hint(NamedTuple):
    """`count` is for "one of the 3 lowest". A hint that says "fell" or "rose" has none."""

    kind: Kind
    look: Look
    count: int = 0


def matches(hint: Hint, shown: Mapping[str, Shown]) -> frozenset[str]:
    """The stocks that fit. None if the page doesn't show clearly which ones."""
    numbers = {slot: getattr(facts, hint.kind) for slot, facts in shown.items()}
    if None in numbers.values():
        return frozenset()
    if hint.look == "fell":
        return frozenset(slot for slot, number in numbers.items() if number < 0)
    if hint.look == "rose":
        return frozenset(slot for slot, number in numbers.items() if number > 0)
    order = sorted(numbers, key=numbers.__getitem__, reverse=hint.look == "highest")
    if numbers[order[hint.count - 1]] == numbers[order[hint.count]]:
        return frozenset()
    return frozenset(order[: hint.count])


def clear_ways(shown: Mapping[str, Shown], winner: str) -> list[tuple[Hint, ...]]:
    """All ways to name the winner with two hints, the easy ones first. With three if needed."""
    signs = [Hint(kind, look) for kind in MOVES for look in ("fell", "rose")]
    places = [Hint(*way) for way in product(KINDS, ("lowest", "highest"), (3, 2))]
    found = {hint: matches(hint, shown) for hint in (*signs, *places)}
    useful = sorted(
        (hint for hint, fits in found.items() if winner in fits and 2 <= len(fits) <= 4),
        key=_ease,
    )
    for size in (2, 3):
        ways = [
            way
            for way in combinations(useful, size)
            if len({hint.kind for hint in way}) == size
            and frozenset.intersection(*(found[hint] for hint in way)) == {winner}
        ]
        if ways:
            return sorted(ways, key=lambda way: sum(map(_ease, way)))
    return []


def _ease(hint: Hint) -> int:
    """Lower is easier. To see a fall is easier than to compare five numbers."""
    return 2 * KINDS.index(hint.kind) + (hint.count > 0)


def read_shown(
    connection: psycopg.Connection, version: str, level: int, day: int
) -> dict[str, Shown]:
    """What the page shows of the five stocks on this day. No later price is even read."""
    rows: dict[str, list[tuple]] = {}
    for slot, *row in connection.execute(NUMBERS, [version, level, day]).fetchall():
        rows.setdefault(slot, []).append(row)
    if tuple(rows) != SLOTS:
        raise LookupError(f"level {level} is not complete")
    return {slot: _shown(found) for slot, found in rows.items()}


def _shown(rows: list[tuple]) -> Shown:
    dates, prices = [row[0] for row in rows], [row[1] for row in rows]
    high, activity, risk = rows[-1][2:]
    changes = {button.name: button.change for button in buttons_on(dates, prices)}
    return Shown(
        calm=_tenths(Fraction(risk, 100)),
        week=changes["1W"],
        today=change(prices[-2], prices[-1]),
        month=changes["1M"],
        high=_tenths(Fraction(100 * (high - prices[-1]), high)),
        busy=None if activity is None else _tenths(Fraction(activity, 100)),
    )


def _tenths(exact: Fraction) -> int:
    return round_half_away(exact * 10)
