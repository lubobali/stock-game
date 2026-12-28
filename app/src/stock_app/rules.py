"""The numbers that make the game easier or harder. They stand only here. Money is in cents."""

from collections.abc import Sequence
from typing import Literal, NamedTuple

# The version of the rules. It is saved with every level, so new rules never judge an old one.
# 1: hearts, without questions. 2: the Joker asks, and every level needs more bots.
# 3: the player sees the stocks first, so the Joker comes on day 4 and not on day 1.
# 4: a wrong answer costs a heart, but the level goes on.
RULES = 4
# On which days the Joker asks, by rules. A game keeps the rules that it began with. Without days
# it can only be read.
JOKER_DAYS = {1: (), 2: (1, 11, 21), 3: (4, 11, 21), 4: (4, 11, 21)}
# From these rules on he has cards: ten new kinds of questions.
CARDS = 3
# From these rules on only the last heart ends a level at once. Before, every wrong answer did.
GOES_ON = 4
HEARTS = 3
# With less money than this on any day, the level ends at once and costs a heart.
DANGER_LINE = 950_000
# With less than this left above the line, the player is warned.
CLOSE = 25_000
# The goal: on the last day be ahead of so many bots, in level 1, 2, 3 and so on. As many passed
# levels as this has win the game.
BOTS = (1, 2, 3, 4, 4)


# "old": the game was played by older rules, so it has no verdict.
Over = Literal["lost", "won", "old"]
Why = Literal["question", "danger", "bots"]


class Ended(NamedTuple):
    """The end of a level: the money, how many bots had less, and the verdict that was saved.

    `passed` is None if the level was played by older rules. `lost`: so many hearts did it cost.
    """

    total: int
    beaten: int
    passed: bool | None
    why: Why | None
    lost: int


def bots_to_beat(level: int) -> int:
    return BOTS[level - 1]


def why_lost(total: int, beaten: int, need: int) -> Why | None:
    """The verdict at the end of a level. The danger line comes first. None: passed.

    `beaten` counts the bots with less money. The same money is not ahead.
    """
    if total < DANGER_LINE:
        return "danger"
    return None if beaten >= need else "bots"


def hearts_after(ended: Sequence[Ended]) -> int:
    return max(0, HEARTS - sum(end.lost for end in ended))


def levels_passed(ended: Sequence[Ended]) -> int:
    return sum(end.passed is True for end in ended)


def how_it_ended(ended: Sequence[Ended]) -> Over | None:
    """Is the game over? `ended` has its finished tries, and no level is being played."""
    if any(end.passed is None for end in ended):
        return "old"
    if hearts_after(ended) == 0:
        return "lost"
    return "won" if levels_passed(ended) >= len(BOTS) else None
