"""The result of a finished level, and all scores. An open level shows only its played days.

Money is in cents, and percents are in hundredths. The engine makes the places and the averages.
"""

from datetime import date
from fractions import Fraction

import psycopg
from stock_engine.results import average_return, percent_return, places

from stock_app.game import Position
from stock_app.history import Strict
from stock_app.market import START_CASH
from stock_app.stocks import STOCKS, StockScore, Traded, all_stocks, traded_on
from stock_app.views import AIS, YOU, ask_ai_totals, hundredths, next_level, race_today

NOTHING, RANDOM = "Do nothing", "Random"  # Two players without any AI, only to compare

TOTALS = """
SELECT player, total FROM market.ai_results
WHERE version = %s AND level = %s AND round_id = %s
"""
WAITS = """
SELECT player, coalesce(problem, 'unknown') AS reason, count(*) FROM market.ai_days
WHERE version = %s AND level = %s AND status = 'broken' GROUP BY player, reason
"""
PERFECT = """
SELECT total FROM market.perfect_answers WHERE version = %s AND level = %s AND round_id = %s
"""


class Runner(Strict):
    """`possible` is the part of the best possible profit. Only a player with a profit has it.

    `waits` has the days when we could not use the answer of an AI, so the day was a wait. The key
    is the reason, for example "too long".
    """

    name: str
    total: int
    profit: int
    place: int
    possible: int | None
    waits: dict[str, int]


class Result(Strict):
    level: int
    first_date: date
    last_date: date
    total: int
    profit: int
    place: int
    beaten: int
    best: int
    do_nothing: int
    random: int
    race: list[Runner]
    stocks: list[Traded]


class LevelScore(Strict):
    level: int
    profit: int
    place: int
    beaten: int


class BotScore(Strict):
    """On how many levels the player had more money than this bot, or the same."""

    name: str
    won: int
    tied: int


class Playing(Strict):
    """The open level, today."""

    level: int
    day: int
    profit: int
    last_day: int | None
    place: int


class Scores(Strict):
    """`profit` counts the open level too. `average` and `bots` count finished levels only."""

    profit: int
    average: int | None
    levels: list[LevelScore]
    bots: list[BotScore]
    stocks: list[StockScore]
    playing: Playing | None
    next_level: int | None


def show_result(connection: psycopg.Connection, now: Position) -> Result:
    totals = _totals(connection, now)
    race = {YOU: now.total} | {name: totals[name] for name in AIS}
    waits = {name: {} for name in race}
    for name, reason, days in connection.execute(WAITS, [now.versions.ai, now.level]):
        waits[name][reason] = days
    best = _perfect(connection, now)
    stocks = connection.execute(STOCKS, [now.versions.prices, now.level]).fetchall()
    return Result(
        first_date=stocks[0][3],
        last_date=stocks[0][4],
        total=now.total,
        best=best,
        do_nothing=totals[NOTHING],
        random=totals[RANDOM],
        race=[
            Runner(
                name=name,
                total=race[name],
                profit=race[name] - START_CASH,
                place=place,
                possible=_possible(race[name], best),
                waits=waits[name],
            )
            for name, place in places(race).items()
        ],
        stocks=[Traded(name=name, **traded_on(now, slot)) for slot, _, name, *_ in stocks],
        **_score(now, totals).model_dump(),
    )


def show_scores(connection: psycopg.Connection, levels: list[Position]) -> Scores:
    """`levels` has all started levels. Only the last one can be open."""
    now = levels[-1] if levels else None
    finished = [level for level in levels if level.finished]
    totals = {done.level: _totals(connection, done) for done in finished}
    playing = _playing(connection, now)
    average = average_return(percent_return(done.total, START_CASH) for done in finished)
    return Scores(
        profit=sum(done.total - START_CASH for done in finished)
        + (playing.profit if playing else 0),
        average=None if average is None else hundredths(average),
        levels=[_score(done, totals[done.level]) for done in finished],
        bots=[
            BotScore(
                name=name,
                won=sum(done.total > totals[done.level][name] for done in finished),
                tied=sum(done.total == totals[done.level][name] for done in finished),
            )
            for name in AIS
        ],
        stocks=all_stocks(connection, finished),
        playing=playing,
        next_level=next_level(connection, now),
    )


def _playing(connection: psycopg.Connection, now: Position | None) -> Playing | None:
    if now is None or now.finished:
        return None
    race = race_today(now.total, dict(ask_ai_totals(connection, now).fetchall()))
    place = next(racer.place for racer in race if racer.name == YOU)
    return Playing(
        level=now.level,
        day=now.day,
        profit=now.total - START_CASH,
        last_day=now.last_day,
        place=place,
    )


def _score(done: Position, totals: dict[str, int]) -> LevelScore:
    race = {YOU: done.total} | {name: totals[name] for name in AIS}
    return LevelScore(
        level=done.level,
        profit=done.total - START_CASH,
        place=places(race)[YOU],
        beaten=sum(done.total > totals[name] for name in AIS),
    )


def _totals(connection: psycopg.Connection, done: Position) -> dict[str, int]:
    """The bots and the simple players, on exactly the same prices."""
    where = [done.versions.ai, done.level, done.round.round_id]
    totals = dict(connection.execute(TOTALS, where).fetchall())
    if missing := {*AIS, NOTHING, RANDOM} - set(totals):
        raise LookupError(f"level {done.level} has no result of {sorted(missing)}")
    return totals


def _perfect(connection: psycopg.Connection, done: Position) -> int:
    where = [done.versions.prices, done.level, done.round.round_id]
    row = connection.execute(PERFECT, where).fetchone()
    if row is None:
        raise LookupError(f"level {done.level} has no perfect answer")
    return row[0]


def _possible(total: int, best: int) -> int | None:
    """Only the best result itself is 100%."""
    if total <= START_CASH or best <= START_CASH:
        return None
    part = hundredths(Fraction(100 * (total - START_CASH), best - START_CASH))
    return part if total == best else min(part, 9_999)
