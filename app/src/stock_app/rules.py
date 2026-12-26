"""The numbers that make the game easier or harder. They stand only here. Money is in cents."""

from collections.abc import Sequence
from typing import Literal, NamedTuple

from stock_app.market import START_CASH

HEARTS = 3
# With less money than this on any day, the level ends at once and costs a heart.
DANGER_LINE = 950_000
# With less than this left above the line, the player is warned.
CLOSE = 25_000
# The goal of a level is this much profit, or to beat this many bots.
PROFIT = 10_000
BOTS_TO_BEAT = 2
# The Joker's riddle. A level has three parts, and each one starts on one of these days.
PARTS = (1, 11, 21)
PART_DAYS = 10
# Every part is bought with this much, so earlier profit never changes the right answer.
PART_CASH = START_CASH
# The goal is a hidden share of the best possible profit, in thousandths: from here up to all of it.
LOWEST_SHARE = 700
# A part where even the best stock makes less than this is boring.
SMALLEST_BEST = 15_000
LEVELS_TO_WIN = 8
# On day 1 a player must buy stocks for this much. Later one share is enough to go on.
FIRST_BUY = 500_000


Over = Literal["lost", "won"]


class Ended(NamedTuple):
    """The end of a level: the money, how many bots had less, and did the danger line stop it?"""

    total: int
    beaten: int
    stopped: bool


def reaches_goal(total: int, beaten: int) -> bool:
    """`beaten` counts the bots with less money. A tie is not a win."""
    return total >= START_CASH + PROFIT or beaten >= BOTS_TO_BEAT


def keeps_heart(total: int, beaten: int, *, stopped: bool) -> bool:
    """At the end of a level. `stopped`: the danger line ended it before its last day."""
    return not stopped and total >= DANGER_LINE and reaches_goal(total, beaten)


def may_go_on(day: int, spent: int, shares: int, first_buy: int) -> bool:
    """No stocks, no next day. `spent` is the cash for the stocks of today.

    A `first_buy` of 0 switches the rule off.
    """
    return first_buy == 0 or (shares > 0 and (day > 1 or spent >= first_buy))


def kept(end: Ended) -> bool:
    return keeps_heart(end.total, end.beaten, stopped=end.stopped)


def hearts_after(ended: Sequence[Ended]) -> int:
    return max(0, HEARTS - sum(not kept(end) for end in ended))


def how_it_ended(ended: Sequence[Ended], open_levels: int) -> Over | None:
    """Is the game over? `ended` has its finished levels, and no level is being played."""
    if hearts_after(ended) == 0:
        return "lost"
    return "won" if 0 < open_levels <= len(ended) else None
