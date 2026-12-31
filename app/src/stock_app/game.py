"""Plays and saves the levels of a player. The engine plays the saved orders again every time."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from importlib.metadata import version
from random import randrange

import psycopg
from psycopg_pool import ConnectionPool
from stock_engine.game_round import GameRound
from stock_engine.play import Order

from stock_app import joker, saves
from stock_app.ai_texts import TABLE as AI_TEXTS
from stock_app.draw import new_level
from stock_app.market import SLOTS, Versions, open_levels, read_round
from stock_app.position import Position, RefusedError, play_on, skip_days
from stock_app.rules import (
    CLOSE,
    DANGER_LINE,
    HEARTS,
    RULES,
    bots_to_beat,
    hearts_after,
    how_it_ended,
    levels_passed,
    why_lost,
)
from stock_app.tables import CREATE_TABLES

ENGINE = version("stock-engine")


class MovedError(Exception):
    """The player is on another level or day now, for example after a click in another tab."""


class Games:
    def __init__(
        self, pool: ConnectionPool, pick: Callable[[int], int] = randrange, rules: int = RULES
    ) -> None:
        """`pick` chooses by chance: from 0 up to the number it gets. New games get `rules`."""
        self._rules = rules
        self._pool = pool
        self._pick = pick
        # A version never changes, so its prices are read only once.
        self._rounds: dict[tuple[str, int], GameRound] = {}

    def create_tables(self) -> None:
        with self._pool.connection() as connection:
            connection.execute(CREATE_TABLES + AI_TEXTS)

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
            next_game, next_step, stage, hearts = self._next(connection, player, now)
            if (game, step) != (next_game, next_step):
                raise MovedError
            chosen = new_level(
                connection, player, game, ready.levels, ready.versions.prices, self._pick
            )
            if chosen is None:
                raise RefusedError("There are no more stocks for this game.")
            level, practice = chosen
            rows = _mixed(self._pick)
            new = saves.SavedLevel(
                game=game,
                step=step,
                level=level,
                versions=ready.versions,
                rules=now.rules if now and game == now.game else self._rules,
                rows=rows,
                stage=stage,
                total=None,
                moves=[],
                asked=(),
                practice=practice,
                hearts=hearts,
            )
            saves.save_start(connection, player, new, ENGINE)
            now = self._play_again(connection, new)
            return joker.ask_today(connection, player, now, self._pick)

    def _next(
        self, connection: psycopg.Connection, player: str, now: Position | None
    ) -> tuple[int, int, int, int]:
        """The game, the try, its level and the hearts that can be started after a finished one."""
        if now is None:
            return 1, 1, 1, HEARTS
        if now.old:
            return now.game + 1, 1, 1, HEARTS
        ended = saves.ended_levels(connection, player, now.game, now.step)
        if how_it_ended(ended):
            return now.game + 1, 1, 1, HEARTS
        return now.game, now.step + 1, 1 + levels_passed(ended), hearts_after(ended)

    def play(
        self, player: str, step: int, day: int, orders: Sequence[Order], game: int = 1
    ) -> Position:
        """Play all orders of today together and go to the next day."""
        return self._save(player, (game, step, day), list(orders))

    def skip(self, player: str, step: int, day: int, game: int = 1) -> Position:
        """Wait 5 days. It stops where the Joker asks, close to the danger line, and at the end."""
        return self._save(player, (game, step, day), None)

    def answer(self, player: str, step: int, day: int, slot: str, game: int = 1) -> Position:
        """The answer to the question of today. A wrong one costs a heart, the last one the game."""
        with self._pool.connection() as connection, connection.transaction():
            now = self._today(connection, player, (game, step, day))
            if now.question is None:
                raise MovedError
            card = now.question.card
            if card and slot not in card.cells:
                raise RefusedError("Choose one of the stocks on the card.")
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

    def _save(
        self, player: str, today: tuple[int, int, int], orders: list[Order] | None
    ) -> Position:
        """Everything is saved, or nothing. Without `orders` it is a skip."""
        with self._pool.connection() as connection, connection.transaction():
            now = self._today(connection, player, today)
            if now.question:
                raise MovedError
            moves = [[] for _ in range(skip_days(now))] if orders is None else [orders]
            after = play_on(now, moves, line=DANGER_LINE, close=DANGER_LINE + CLOSE)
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
        why = "question" if end.wrong else why_lost(end.total, beaten, bots_to_beat(end.stage))
        saves.save_result(connection, (player, end.game, end.level), end.total, why)

    def _locked_position(self, connection: psycopg.Connection, player: str) -> Position | None:
        saved = saves.lock_and_read(connection, player)
        return self._play_again(connection, saved) if saved else None

    def _position(self, connection: psycopg.Connection, player: str) -> Position | None:
        saved = saves.last_level(connection, player)
        return self._play_again(connection, saved) if saved else None

    def _play_again(self, connection: psycopg.Connection, saved: saves.SavedLevel) -> Position:
        game = self._round(connection, saved.versions, saved.level)
        start = Position(
            level=saved.level,
            versions=saved.versions,
            round=game,
            days=(),
            game=saved.game,
            step=saved.step,
            stage=saved.stage,
            rows=saved.rows,
            practice=saved.practice,
            rules=saved.rules,
            asked=saved.asked,
            hearts=saved.hearts,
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
