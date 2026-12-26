"""Plays and saves the levels of a player. The engine plays the saved orders again every time."""

from collections.abc import Sequence
from dataclasses import dataclass
from importlib.metadata import version

import psycopg
from psycopg_pool import ConnectionPool
from stock_engine.game_round import GameRound
from stock_engine.play import DayResult, Order, Status, play_day
from stock_engine.portfolio import Portfolio

from stock_app import saves
from stock_app.market import DAYS, Versions, open_levels, read_round

SKIP = 5
ENGINE = version("stock-engine")


class MovedError(Exception):
    """The player is on another level or day now, for example after a click in another tab."""


class RefusedError(Exception):
    """It is not possible. The message is for the player."""


@dataclass(frozen=True)
class Position:
    """Where the player is in a level. `round` also has the future prices: never send it."""

    level: int
    versions: Versions
    round: GameRound
    days: tuple[DayResult, ...]

    @property
    def finished(self) -> bool:
        return len(self.days) == DAYS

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
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool
        # A version never changes, so its prices are read only once.
        self._rounds: dict[tuple[str, int], GameRound] = {}

    def create_tables(self) -> None:
        with self._pool.connection() as connection:
            connection.execute(saves.CREATE_TABLES)

    def position(self, player: str) -> Position | None:
        """The last started level. None for a new player."""
        with self._pool.connection() as connection:
            return self._position(connection, player)

    def levels(self, player: str) -> list[Position]:
        """All started levels, played again from the saved orders. Only the last can be open."""
        with self._pool.connection() as connection:
            saved = saves.all_levels(connection, player)
            return [self._play_again(connection, level) for level in saved]

    def start(self, player: str, level: int) -> Position:
        """Start the next level. If it is started already, nothing changes."""
        with self._pool.connection() as connection, connection.transaction():
            saves.add_player(connection, player)
            now = self._locked_position(connection, player)
            if now and now.level == level:
                return now
            if level != (now.level + 1 if now else 1) or (now and not now.finished):
                raise MovedError
            ready = open_levels(connection)
            if ready is None or level > ready.levels:
                raise RefusedError("This level is not open yet.")
            game = self._round(connection, ready.versions, level)
            saves.save_start(connection, player, level, ready.versions, ENGINE)
            return Position(level, ready.versions, game, ())

    def play(self, player: str, level: int, day: int, orders: Sequence[Order]) -> Position:
        """Play all orders of today together and go to the next day."""
        return self._save(player, level, day, [list(orders)])

    def skip(self, player: str, level: int, day: int) -> Position:
        """Wait 5 days, or until the end of the level."""
        return self._save(player, level, day, [[]] * min(SKIP, DAYS - day))

    def _save(self, player: str, level: int, day: int, moves: list[list[Order]]) -> Position:
        """Everything is saved, or nothing."""
        with self._pool.connection() as connection, connection.transaction():
            now = self._locked_position(connection, player)
            if now is None or now.finished or (now.level, now.day) != (level, day):
                raise MovedError
            after = _play(now, moves)
            saves.save_days(connection, player, level, day, moves)
            if after.finished:
                saves.save_result(connection, player, level, after.total)
            return after

    def _locked_position(self, connection: psycopg.Connection, player: str) -> Position | None:
        saved = saves.lock_and_read(connection, player)
        return self._play_again(connection, saved) if saved else None

    def _position(self, connection: psycopg.Connection, player: str) -> Position | None:
        saved = saves.last_level(connection, player)
        return self._play_again(connection, saved) if saved else None

    def _play_again(self, connection: psycopg.Connection, saved: saves.SavedLevel) -> Position:
        game = self._round(connection, saved.versions, saved.level)
        return _play(Position(saved.level, saved.versions, game, ()), saved.moves)

    def _round(self, connection: psycopg.Connection, versions: Versions, level: int) -> GameRound:
        key = (versions.prices, level)
        if key not in self._rounds:
            self._rounds[key] = read_round(connection, *key)
        return self._rounds[key]


def _play(now: Position, moves: Sequence[Sequence[Order]]) -> Position:
    """Day 30 has no trading, so it is counted together with day 29."""
    days, portfolio = list(now.days), now.portfolio
    for orders in [*moves, []] if len(days) + len(moves) == DAYS - 1 else moves:
        result = play_day(now.round, portfolio, day=len(days) + 1, orders=orders)
        if result.status is Status.BROKEN:
            raise RefusedError(_why(result.reason or ""))
        days.append(result)
        portfolio = result.portfolio
    return Position(now.level, now.versions, now.round, tuple(days))


def _why(reason: str) -> str:
    """The engine's reason in simple words, without its short names for the stocks."""
    if reason.startswith("not enough cash"):
        return "You don't have enough money for these orders."
    if reason.startswith("can't sell"):
        return "You can't sell more shares than you have."
    return "These orders are not possible."
