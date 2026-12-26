"""The Joker's riddle for one part of a level: which stock is the best for the next days?

It knows the future prices, so a riddle must never leave the server before its part is over.
Only the hints may, and the goal after the player has bought.
"""

from collections.abc import Mapping
from typing import NamedTuple

from stock_engine.game_round import GameRound

from stock_app.hints import Hint, Shown, clear_ways
from stock_app.rules import (
    DANGER_LINE,
    LEVELS_TO_WIN,
    LOWEST_SHARE,
    PART_CASH,
    PART_DAYS,
    PARTS,
    SMALLEST_BEST,
)

DOLLAR = 100


class Riddle(NamedTuple):
    """`best` is the most that the winner makes, on `best_day`. Money is in cents."""

    start: int
    winner: str
    best: int
    best_day: int
    goal: int
    hints: tuple[Hint, ...]


class NoRiddleError(Exception):
    """This part can't be played. The message says why, without a price."""


def profits(game: GameRound, start: int, slot: str) -> list[int]:
    """What the stock makes on every day of the part, if it is bought on the first one."""
    prices = [game.prices_on(day)[slot] for day in range(start, start + PART_DAYS)]
    shares = PART_CASH // prices[0]
    return [shares * (price - prices[0]) for price in prices]


def make_riddle(
    game: GameRound, start: int, shown: Mapping[str, Shown], *, share: int, level: int
) -> Riddle:
    """`share` from 0 to 1,000 is the secret of the goal. Take a new random one for every riddle.

    `level` is the one that the player sees: the hints of level 1 are the easiest.
    """
    if start not in PARTS:
        raise ValueError(f"there is no part from day {start}")
    if not 0 <= share <= 1_000:
        raise ValueError(f"there is no share {share}")
    made = {slot: profits(game, start, slot) for slot in game.stocks}
    # The danger line doesn't count here: with earlier profit a player can live through a fall.
    most = {slot: max(money) for slot, money in made.items()}
    second, winner = sorted(most, key=most.__getitem__)[-2:]
    best = most[winner]
    if best < SMALLEST_BEST:
        raise NoRiddleError("flat")
    days = made[winner].index(best)
    if PART_CASH + min(made[winner][: days + 1]) < DANGER_LINE:
        raise NoRiddleError("the best stock falls too low first")
    goal = _goal(best, most[second], share)
    ways = clear_ways(shown, winner)
    if not ways:
        raise NoRiddleError("no clear hints")
    step = min(level, LEVELS_TO_WIN) - 1
    hints = ways[step * (len(ways) - 1) // (LEVELS_TO_WIN - 1)]
    return Riddle(start, winner, best, start + days, goal, hints)


def _goal(best: int, second: int, share: int) -> int:
    """Whole dollars, more than any other stock makes, and never more than the best."""
    lowest = max(-(-best * LOWEST_SHARE // 1_000), second + 1)
    low, high = -(-lowest // DOLLAR), best // DOLLAR
    if low > high:
        raise NoRiddleError("two stocks are too close")
    return (low + (high - low) * share // 1_000) * DOLLAR
