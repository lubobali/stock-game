"""Plays and saves the levels of a player. The engine plays the saved orders again every time."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from importlib.metadata import version
from random import randrange

import psycopg
from psycopg_pool import ConnectionPool
from stock_engine.game_round import GameRound
from stock_engine.play import DayResult, Order, Status, play_day
from stock_engine.portfolio import Portfolio

from stock_app import saves
from stock_app.market import DAYS, SLOTS, Versions, open_levels, read_round
from stock_app.rules import DANGER_LINE, FIRST_BUY, how_it_ended, may_go_on
from stock_app.tables import CREATE_TABLES

SKIP = 5
ENGINE = version("stock-engine")


class MovedError(Exception):
    """The player is on another level or day now, for example after a click in another tab."""


class RefusedError(Exception):
    """It is not possible. The message is for the player."""


@dataclass(frozen=True)
class Position:
    """Where the player is in a level. `round` also has the future prices: never send it.

    `rows` is the order of the stocks on the page.

    `level` says which prices, `step` is the level number on the screen of this `game`.
    `stopped`: the level ended before its last day, because the money fell below the danger line.
    """

    level: int
    versions: Versions
    round: GameRound
    days: tuple[DayResult, ...]
    game: int
    step: int
    rows: tuple[str, ...] = SLOTS
    practice: bool = False
    stopped: bool = False

    @property
    def finished(self) -> bool:
        return self.stopped or len(self.days) == DAYS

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


class Games:
    def __init__(
        self,
        pool: ConnectionPool,
        first_buy: int = FIRST_BUY,
        pick: Callable[[int], int] = randrange,
    ) -> None:
        """`pick` chooses by chance: from 0 up to the number it gets."""
        self._pool = pool
        self._first_buy = first_buy
        self._pick = pick
        # A version never changes, so its prices are read only once.
        self._rounds: dict[tuple[str, int], GameRound] = {}

    def create_tables(self) -> None:
        with self._pool.connection() as connection:
            connection.execute(CREATE_TABLES)

    def position(self, player: str) -> Position | None:
        """The last started level. None for a new player."""
        with self._pool.connection() as connection:
            return self._position(connection, player)

    def levels(self, player: str, game: int) -> list[Position]:
        """All started levels of one game, played again from the saved orders."""
        with self._pool.connection() as connection:
            saved = saves.levels_of(connection, player, game)
            return [self._play_again(connection, level) for level in saved]

    def start(self, player: str, step: int, game: int = 1) -> Position:
        """Start the next level, or a new game. If it is started already, nothing changes."""
        with self._pool.connection() as connection, connection.transaction():
            saves.add_player(connection, player)
            now = self._locked_position(connection, player)
            if now and (now.game, now.step) == (game, step):
                return now
            if now and not now.finished:
                raise MovedError
            ready = open_levels(connection)
            if ready is None:
                raise RefusedError("This level is not open yet.")
            if (game, step) != self._next(connection, player, now, ready.levels):
                raise MovedError
            level, practice = saves.new_level(connection, player, game, ready.levels, self._pick)
            rows = _mixed(self._pick)
            new = saves.SavedLevel(game, step, level, ready.versions, rows, None, [], practice)
            saves.save_start(connection, player, new, ENGINE)
            return self._play_again(connection, new)

    def _next(
        self, connection: psycopg.Connection, player: str, now: Position | None, levels: int
    ) -> tuple[int, int]:
        """The game and the step that can be started after a finished level."""
        if now is None:
            return 1, 1
        ended = saves.ended_levels(connection, player, now.game, now.step)
        return (now.game + 1, 1) if how_it_ended(ended, levels) else (now.game, now.step + 1)

    def play(
        self, player: str, step: int, day: int, orders: Sequence[Order], game: int = 1
    ) -> Position:
        """Play all orders of today together and go to the next day."""
        return self._save(player, (game, step, day), [list(orders)])

    def skip(self, player: str, step: int, day: int, game: int = 1) -> Position:
        """Wait 5 days, or until the end of the level."""
        return self._save(player, (game, step, day), [[]] * min(SKIP, DAYS - day))

    def _save(self, player: str, today: tuple[int, int, int], moves: list[list[Order]]) -> Position:
        """Everything is saved, or nothing."""
        with self._pool.connection() as connection, connection.transaction():
            now = self._locked_position(connection, player)
            if now is None or now.finished or (now.game, now.step, now.day) != today:
                raise MovedError
            after = _play(now, moves, line=DANGER_LINE)
            self._check_owns(now, after.days[len(now.days)].portfolio)
            played = moves[: len(after.days) - len(now.days)]
            where = (player, now.game, now.level)
            saves.save_days(connection, where, now.day, played)
            if after.finished:
                saves.save_result(connection, where, after.total)
            return after

    def _check_owns(self, now: Position, after: Portfolio) -> None:
        """Only the first of the days needs a look: on the skipped ones nothing is sold."""
        spent = now.portfolio.cash - after.cash
        shares = sum(held.shares for held in after.holdings)
        if not may_go_on(now.day, spent, shares, self._first_buy):
            first = f"stocks for at least ${self._first_buy // 100:,}"
            need = first if now.day == 1 else "at least one share"
            raise RefusedError(f"No stocks, no game! You need {need} to go on.")

    def _locked_position(self, connection: psycopg.Connection, player: str) -> Position | None:
        saved = saves.lock_and_read(connection, player)
        return self._play_again(connection, saved) if saved else None

    def _position(self, connection: psycopg.Connection, player: str) -> Position | None:
        saved = saves.last_level(connection, player)
        return self._play_again(connection, saved) if saved else None

    def _play_again(self, connection: psycopg.Connection, saved: saves.SavedLevel) -> Position:
        game = self._round(connection, saved.versions, saved.level)
        start = Position(
            *(saved.level, saved.versions, game, (), saved.game, saved.step, saved.rows),
            practice=saved.practice,
        )
        now = _play(start, saved.moves)
        # The line is not judged again: a level keeps the end that was saved.
        return replace(now, stopped=saved.total is not None and not now.finished)

    def _round(self, connection: psycopg.Connection, versions: Versions, level: int) -> GameRound:
        key = (versions.prices, level)
        if key not in self._rounds:
            self._rounds[key] = read_round(connection, *key)
        return self._rounds[key]


def _mixed(pick: Callable[[int], int]) -> tuple[str, ...]:
    """The five stocks in a new order. Every order is equally likely."""
    left = list(SLOTS)
    return tuple(left.pop(pick(len(left))) for _ in SLOTS)


def _play(now: Position, moves: Sequence[Sequence[Order]], line: int = 0) -> Position:
    """Day 30 has no trading, so it is counted together with day 29.

    It stops on the first day with less money than `line`. On day 30 the level is over anyway.
    """
    for orders in [*moves, []] if len(now.days) + len(moves) == DAYS - 1 else moves:
        result = play_day(now.round, now.portfolio, day=len(now.days) + 1, orders=orders)
        if result.status is Status.BROKEN:
            raise RefusedError(_why(result.reason or ""))
        now = replace(now, days=(*now.days, result))
        if now.total < line and now.day < DAYS:
            return replace(now, stopped=True)
    return now


def _why(reason: str) -> str:
    """The engine's reason in simple words, without its short names for the stocks."""
    if reason.startswith("not enough cash"):
        return "You don't have enough money for these orders."
    if reason.startswith("can't sell"):
        return "You can't sell more shares than you have."
    return "These orders are not possible."
