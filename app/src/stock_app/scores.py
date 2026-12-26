"""All scores of a player. An open level shows only its played days.

Money is in cents, and percents are in hundredths. The engine makes the places and the averages.
"""

import psycopg
from stock_engine.results import average_return, percent_return

from stock_app.market import AIS, START_CASH
from stock_app.position import Position
from stock_app.results import LevelScore, score_of, totals_of
from stock_app.rules import Ended, Over, how_it_ended, levels_passed
from stock_app.stocks import StockScore, all_stocks
from stock_app.strict import Strict
from stock_app.views import YOU, ask_ai_totals, hundredths, race_today


class BotScore(Strict):
    """On how many levels the player had more money than this bot, or the same."""

    name: str
    won: int
    tied: int


class Playing(Strict):
    """The open level, today."""

    step: int
    level: int
    day: int
    profit: int
    last_day: int | None
    place: int


class OneGame(Strict):
    """One line of the list. Only finished tries count, and `passed` of them reached the goal."""

    game: int
    tries: int
    passed: int
    profit: int
    over: Over | None


class Scores(Strict):
    """The scores of one game, so nothing is counted twice. `games` has all, the newest first.

    `profit` counts the open level too. `average` and `bots` count finished levels only.
    `best` is the game with the most passed levels, then with the most money.
    """

    game: int
    games: list[OneGame]
    best: int | None
    profit: int
    average: int | None
    levels: list[LevelScore]
    bots: list[BotScore]
    stocks: list[StockScore]
    playing: Playing | None


def show_scores(
    connection: psycopg.Connection,
    game: int,
    newest: int,
    levels: list[Position],
    ended: dict[int, list[Ended]],
) -> Scores:
    """`levels` are the started ones of this `game`, `ended` the finished ones of every game.

    `newest` is the number of the last game.
    """
    now = levels[-1] if levels else None
    finished = [level for level in levels if level.finished]
    totals = {done.step: totals_of(connection, done) for done in finished}
    playing = _playing(connection, now)
    average = average_return(percent_return(done.total, START_CASH) for done in finished)
    # A level that ended after `levels` was read must not be in one list only.
    ended = ended | {game: ended.get(game, [])[: len(finished)]}
    games = [
        OneGame(
            game=number,
            tries=len(ends),
            passed=levels_passed(ends),
            profit=sum(end.total - START_CASH for end in ends),
            over=how_it_ended(ends),
        )
        for number, ends in ((one, ended.get(one, [])) for one in range(newest, 0, -1))
    ]
    best = max(
        (one for one in games if one.tries), key=lambda one: (one.passed, one.profit), default=None
    )
    return Scores(
        game=game,
        games=games,
        best=best.game if best else None,
        profit=sum(done.total - START_CASH for done in finished)
        + (playing.profit if playing else 0),
        average=None if average is None else hundredths(average),
        levels=[
            score_of(done, totals[done.step], end)
            for done, end in zip(finished, ended[game], strict=True)
        ],
        bots=[
            BotScore(
                name=name,
                won=sum(done.total > totals[done.step][name] for done in finished),
                tied=sum(done.total == totals[done.step][name] for done in finished),
            )
            for name in AIS
        ],
        stocks=all_stocks(connection, finished),
        playing=playing,
    )


def _playing(connection: psycopg.Connection, now: Position | None) -> Playing | None:
    if now is None or not now.playing:
        return None
    race = race_today(now.total, dict(ask_ai_totals(connection, now).fetchall()))
    place = next(racer.place for racer in race if racer.name == YOU)
    return Playing(
        step=now.step,
        level=now.stage,
        day=now.day,
        profit=now.total - START_CASH,
        last_day=now.last_day,
        place=place,
    )
