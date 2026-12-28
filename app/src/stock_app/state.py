"""Where the player is: the level of today, or the one that can be started next."""

import psycopg

from stock_app.market import START_CASH, open_levels
from stock_app.position import Position
from stock_app.rules import (
    BOTS,
    DANGER_LINE,
    HEARTS,
    Ended,
    Over,
    hearts_after,
    how_it_ended,
    levels_passed,
)
from stock_app.strict import Strict
from stock_app.views import Today, show_today


class Finished(Strict):
    """All finished tries of this game together."""

    tries: int
    passed: int
    profit: int


class Rules(Strict):
    """For the texts of the page, so every number stands only in rules.py."""

    hearts: int = HEARTS
    line: int = DANGER_LINE
    bots: tuple[int, ...] = BOTS


class State(Strict):
    """The try `next_step` of `next_game` can be started now. It is on `next_level`, or None if no
    level is open. `again`: this level was just lost. `hearts` are left now. `finished_step` was
    played last.

    `stocks`: how many different stocks a new level can have, and
    `answers` and `bot_games` what the bots did in all of them. None while a level is played.
    `over`: all hearts of this game are lost, or all levels are passed, or it has older rules.
    """

    game: int
    over: Over | None
    today: Today | None
    next_game: int
    next_step: int
    next_level: int | None
    stocks: int | None
    answers: int | None
    bot_games: int | None
    again: bool
    finished_step: int | None
    scores: Finished | None
    hearts: int
    rules: Rules


def show_state(connection: psycopg.Connection, now: Position | None, ended: list[Ended]) -> State:
    """`ended` has every level that is over, also `now` if it is."""
    playing = now is not None and now.playing
    game, step = (now.game, now.step) if now else (1, 0)
    ready = None if playing else open_levels(connection)
    over = None if playing else "old" if now and now.old else how_it_ended(ended)
    return State(
        game=game,
        over=over,
        today=show_today(connection, now) if playing else None,
        next_game=game + 1 if over else game,
        next_step=1 if over else step + 1,
        next_level=None if not ready else 1 if over else 1 + levels_passed(ended),
        stocks=ready.stocks if ready else None,
        answers=ready.answers if ready else None,
        bot_games=ready.bot_games if ready else None,
        again=over is None and not playing and bool(ended) and ended[-1].passed is False,
        finished_step=step if now and now.finished else None,
        scores=finished(ended) if ended else None,
        hearts=hearts_after(ended) - (now.mistakes if playing else 0),
        rules=Rules(),
    )


def finished(ended: list[Ended]) -> Finished:
    return Finished(
        tries=len(ended),
        passed=levels_passed(ended),
        profit=sum(end.total - START_CASH for end in ended),
    )
