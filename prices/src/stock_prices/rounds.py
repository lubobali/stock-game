"""Pick the rounds from the seed. This code never sees a price or a result."""

import random
from collections.abc import Sequence
from dataclasses import dataclass

STOCKS_PER_ROUND = 5
# The engine and the AI players see these names, never the real ones.
SLOTS = ("A", "B", "C", "D", "E")
DAYS_BEFORE = 251
DAYS_PLAYED = 30


@dataclass(frozen=True)
class Pick:
    number: int
    stocks: tuple[str, ...]
    day_1: int
    """The place of game day 1 in the list of trading days, counted from 0."""


def pick_rounds(stocks: Sequence[str], days: int, seed: int, count: int) -> list[Pick]:
    """The order of the stocks is random too, so "Stock A" means nothing."""
    starts = days - DAYS_BEFORE - DAYS_PLAYED + 1
    if starts < 1:
        raise ValueError(f"{days} days are not enough for one round")
    dice = random.Random(seed)
    return [
        Pick(
            number,
            tuple(dice.sample(stocks, STOCKS_PER_ROUND)),
            DAYS_BEFORE + dice.randrange(starts),
        )
        for number in range(1, count + 1)
    ]
