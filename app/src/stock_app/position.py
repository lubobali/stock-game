"""Where a player is in a level, and what happens there with the orders of some days."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from stock_engine.game_round import GameRound
from stock_engine.play import DayResult, Order, Status, play_day
from stock_engine.portfolio import Portfolio

from stock_app.market import DAYS, SLOTS, Versions
from stock_app.question import Asked, Question
from stock_app.rules import CLOSE, DANGER_LINE, GOES_ON, HEARTS, JOKER_DAYS, RULES

SKIP = 5


class RefusedError(Exception):
    """It is not possible. The message is for the player."""


@dataclass(frozen=True)
class Position:
    """Where the player is in a level. `round` also has the future prices: never send it.

    `rows` is the order of the stocks on the page.

    `level` says which prices. `step` is the number of the try in this `game`, and `stage` the level
    on the page: after a lost heart the same stage comes again.
    `rules` is the version that it was started with, and `asked` has the questions of the Joker.
    `hearts`: so many were left when it was started.
    `stopped`: the level ended before its last day, because the money fell below the danger line.
    """

    level: int
    versions: Versions
    round: GameRound
    days: tuple[DayResult, ...]
    game: int
    step: int
    stage: int
    rows: tuple[str, ...] = SLOTS
    practice: bool = False
    rules: int = RULES
    asked: tuple[Asked, ...] = ()
    hearts: int = HEARTS
    stopped: bool = False

    @property
    def finished(self) -> bool:
        return self.stopped or self.wrong or len(self.days) == DAYS

    @property
    def old(self) -> bool:
        """From before the Joker. It can only be read, not played."""
        return not self.joker_days

    @property
    def joker_days(self) -> tuple[int, ...]:
        return JOKER_DAYS[self.rules]

    @property
    def playing(self) -> bool:
        return not (self.finished or self.old)

    @property
    def question(self) -> Question | None:
        """The one that waits for an answer now."""
        waits = self.asked and self.asked[-1].given is None
        return self.asked[-1].question if waits else None

    @property
    def mistakes(self) -> int:
        """Each wrong answer costs a heart."""
        return sum(one.given not in (None, one.question.answer) for one in self.asked)

    @property
    def wrong(self) -> bool:
        """Did a wrong answer end it?"""
        return self.mistakes >= (self.hearts if self.rules >= GOES_ON else 1)

    @property
    def day(self) -> int:
        return min(len(self.days) + 1, DAYS)

    @property
    def portfolio(self) -> Portfolio:
        return self.days[-1].portfolio if self.days else Portfolio.start(self.round)

    @property
    def total(self) -> int:
        """At today's prices."""
        return self.portfolio.total(self.round.prices_on(self.day))

    @property
    def last_day(self) -> int | None:
        """How much the last price change won or lost. A trade doesn't change a total."""
        if not self.days:
            return None
        return self.total - self.portfolio.total(self.round.prices_on(self.day - 1))


def skip_days(now: Position) -> int:
    """At most 5, never over a day when the Joker asks, and only one if the danger line is close."""
    if now.total < DANGER_LINE + CLOSE:
        return 1
    return min(SKIP, *(stop - now.day for stop in (*now.joker_days, DAYS) if stop > now.day))


def play_on(
    now: Position, moves: Sequence[Sequence[Order]], line: int = 0, close: int = 0
) -> Position:
    """Day 30 has no trading, so it is counted together with day 29.

    It ends on the first day with less money than `line`, and waits on a day with less than `close`.
    On day 30 the level is over anyway.
    """
    for orders in [*moves, []] if len(now.days) + len(moves) == DAYS - 1 else moves:
        result = play_day(now.round, now.portfolio, day=len(now.days) + 1, orders=orders)
        if result.status is Status.BROKEN:
            raise RefusedError(_why(result.reason or ""))
        now = replace(now, days=(*now.days, result))
        if now.total < line and now.day < DAYS:
            return replace(now, stopped=True)
        if now.total < close and now.day < DAYS:
            return now
    return now


def _why(reason: str) -> str:
    """The engine's reason in simple words, without its short names for the stocks."""
    if reason.startswith("not enough cash"):
        return "You don't have enough money for these orders."
    if reason.startswith("can't sell"):
        return "You can't sell more shares than you have."
    return "These orders are not possible."
