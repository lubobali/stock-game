"""The numbers that make the game easier or harder. They stand only here. Money is in cents."""

from collections.abc import Sequence
from typing import Literal, NamedTuple

from stock_app.market import START_CASH

# The version of the rules. It is saved with every level, so new rules never judge an old one.
# 1: hearts, without questions. 2: the Joker asks.
RULES = 2
HEARTS = 3
# With less money than this on any day, the level ends at once and costs a heart.
DANGER_LINE = 950_000
# With less than this left above the line, the player is warned.
CLOSE = 25_000
# The goal of a level is this much profit, or to beat this many bots.
PROFIT = 10_000
BOTS_TO_BEAT = 2
# On day 1 a player must buy stocks for this much. Later one share is enough to go on.
FIRST_BUY = 500_000


# "old": the game was played by older rules, so it has no verdict.
Over = Literal["lost", "won", "old"]
Why = Literal["question", "danger", "bots"]


class Ended(NamedTuple):
    """The end of a level: the money, how many bots had less, and the verdict that was saved.

    `passed` is None if the level was played by older rules.
    """

    total: int
    beaten: int
    passed: bool | None
    why: Why | None


def reaches_goal(total: int, beaten: int) -> bool:
    """`beaten` counts the bots with less money. A tie is not a win."""
    return total >= START_CASH + PROFIT or beaten >= BOTS_TO_BEAT


def why_lost(total: int, beaten: int) -> Why | None:
    """The verdict at the end of a level. The danger line comes first. None: passed."""
    if total < DANGER_LINE:
        return "danger"
    return None if reaches_goal(total, beaten) else "bots"


def may_go_on(day: int, spent: int, shares: int, first_buy: int) -> bool:
    """No stocks, no next day. `spent` is the cash for the stocks of today.

    A `first_buy` of 0 switches the rule off.
    """
    return first_buy == 0 or (shares > 0 and (day > 1 or spent >= first_buy))


def hearts_after(ended: Sequence[Ended]) -> int:
    return max(0, HEARTS - sum(end.passed is False for end in ended))


def how_it_ended(ended: Sequence[Ended], open_levels: int) -> Over | None:
    """Is the game over? `ended` has its finished levels, and no level is being played."""
    if any(end.passed is None for end in ended):
        return "old"
    if hearts_after(ended) == 0:
        return "lost"
    return "won" if 0 < open_levels <= len(ended) else None
