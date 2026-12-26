"""Plays and saves the levels of a player. The engine plays the saved orders again every time."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from importlib.metadata import version
from random import randrange

import psycopg
from psycopg_pool import ConnectionPool
from stock_engine.game_round import GameRound
from stock_engine.play import Order
from stock_engine.portfolio import Portfolio

from stock_app import joker, saves
from stock_app.market import SLOTS, Versions, open_levels, read_round
from stock_app.position import Position, RefusedError, play_on, skip_days
from stock_app.rules import DANGER_LINE, FIRST_BUY, RULES, how_it_ended, may_go_on, why_lost
from stock_app.tables import CREATE_TABLES

ENGINE = version("stock-engine")


class MovedError(Exception):
    """The player is on another level or day now, for example after a click in another tab."""


class Games:
    def __init__(
        self,
        pool: ConnectionPool,
        first_buy: int = FIRST_BUY,
        pick: Callable[[int], int] = randrange,
    ) -> None:
        """`pick` chooses by chance: from 0 up to the number it gets."""
        self._pool = pool
        self.first_buy = first_buy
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
            if now and now.playing:
                raise MovedError
            ready = open_levels(connection)
            if ready is None:
                raise RefusedError("This level is not open yet.")
            if (game, step) != self._next(connection, player, now, ready.levels):
                raise MovedError
            level, practice = saves.new_level(connection, player, game, ready.levels, self._pick)
            rows = _mixed(self._pick)
            new = saves.SavedLevel(
                *(game, step, level, ready.versions, RULES, rows), None, [], (), practice
            )
            saves.save_start(connection, player, new, ENGINE)
            now = self._play_again(connection, new)
            return joker.ask_today(connection, player, now, self._pick)

    def _next(
        self, connection: psycopg.Connection, player: str, now: Position | None, levels: int
    ) -> tuple[int, int]:
        """The game and the step that can be started after a finished level."""
        if now is None:
            return 1, 1
        if now.old:
            return now.game + 1, 1
        ended = saves.ended_levels(connection, player, now.game, now.step)
        return (now.game + 1, 1) if how_it_ended(ended, levels) else (now.game, now.step + 1)

    def play(
        self, player: str, step: int, day: int, orders: Sequence[Order], game: int = 1
    ) -> Position:
        """Play all orders of today together and go to the next day."""
        return self._save(player, (game, step, day), [list(orders)])

    def skip(self, player: str, step: int, day: int, game: int = 1) -> Position:
        """Wait 5 days, or until the Joker has a question, or until the end of the level."""
        return self._save(player, (game, step, day), [[]] * skip_days(day))

    def answer(self, player: str, step: int, day: int, slot: str, game: int = 1) -> Position:
        """The answer to the question of today. A wrong one ends the level."""
        with self._pool.connection() as connection, connection.transaction():
            now = self._today(connection, player, (game, step, day))
            if now.question is None:
                raise MovedError
            after = replace(now, asked=(*now.asked[:-1], now.asked[-1]._replace(given=slot)))
            joker.save_answer(connection, (player, now.game, now.level), day, slot)
            if after.finished:
                self._save_end(connection, player, after)
            return after

    def _today(
        self, connection: psycopg.Connection, player: str, today: tuple[int, int, int]
    ) -> Position:
        """The level of the player, if this click is for its day."""
        now = self._locked_position(connection, player)
        if not (now and now.playing and (now.game, now.step, now.day) == today):
            raise MovedError
        return now

    def _save(self, player: str, today: tuple[int, int, int], moves: list[list[Order]]) -> Position:
        """Everything is saved, or nothing."""
        with self._pool.connection() as connection, connection.transaction():
            now = self._today(connection, player, today)
            if now.question:
                raise MovedError
            after = play_on(now, moves, line=DANGER_LINE)
            self._check_owns(now, after.days[len(now.days)].portfolio)
            played = moves[: len(after.days) - len(now.days)]
            where = (player, now.game, now.level)
            saves.save_days(connection, where, now.day, played)
            if after.finished:
                self._save_end(connection, player, after)
                return after
            return joker.ask_today(connection, player, after, self._pick)

    def _save_end(self, connection: psycopg.Connection, player: str, end: Position) -> None:
        """The verdict is made once, here. Later nobody counts it again."""
        beaten = saves.beaten_bots(connection, end.versions.ai, end.level, end.day, end.total)
        why = "question" if end.wrong else why_lost(end.total, beaten)
        saves.save_result(connection, (player, end.game, end.level), end.total, why)

    def _check_owns(self, now: Position, after: Portfolio) -> None:
        """Only the first of the days needs a look: on the skipped ones nothing is sold."""
        spent = now.portfolio.cash - after.cash
        shares = sum(held.shares for held in after.holdings)
        if not may_go_on(now.day, spent, shares, self.first_buy):
            first = f"stocks for at least ${self.first_buy // 100:,}"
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
            rules=saved.rules,
            asked=saved.asked,
        )
        now = play_on(start, saved.moves)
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
