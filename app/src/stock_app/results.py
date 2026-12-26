"""The result of one finished level. Money is in cents, and percents are in hundredths."""

from datetime import date
from fractions import Fraction

import psycopg
from stock_engine.results import places

from stock_app.joker import Missed, show_missed
from stock_app.market import AIS, DAYS, START_CASH
from stock_app.position import Position
from stock_app.rules import Ended, Why, hearts_after
from stock_app.stocks import STOCKS, Traded, traded_on
from stock_app.strict import Strict
from stock_app.views import DATE, YOU, hundredths

NOTHING, RANDOM = "Do nothing", "Random"  # Two players without any AI, only to compare

TOTALS = """
SELECT player, total FROM market.ai_results
WHERE version = %s AND level = %s AND round_id = %s
"""
TOTALS_ON_DAY = """
SELECT player, total FROM market.ai_days WHERE version = %s AND level = %s AND day = %s
"""
WAITS = """
SELECT player, coalesce(problem, 'unknown') AS reason, count(*) FROM market.ai_days
WHERE version = %s AND level = %s AND day <= %s AND player = ANY(%s) AND status = 'broken'
GROUP BY player, reason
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


class Worst(Strict):
    """The stock that lost the most money."""

    name: str
    profit: int


class Result(Strict):
    """`day` is 30, or the day when it was stopped. `hearts` were left after this level.

    `kept` is None if the level was played by older rules. `why` says how the heart was lost, and
    `question` is the one with the wrong answer.
    """

    level: int
    practice: bool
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
    day: int
    stopped: bool
    kept: bool | None
    why: Why | None
    question: Missed | None
    names: dict[str, str]
    hearts: int
    worst: Worst | None


class LevelScore(Strict):
    """`level` is the number on the screen. `practice`: seen before in an older game."""

    level: int
    practice: bool
    profit: int
    place: int
    beaten: int


def show_result(connection: psycopg.Connection, now: Position, ended: list[Ended]) -> Result:
    """`ended` has all levels up to this one."""
    totals = totals_of(connection, now)
    race = {YOU: now.total} | {name: totals[name] for name in AIS}
    waits = {name: {} for name in race}
    where = [now.versions.ai, now.level, now.day, list(AIS)]
    for name, reason, days in connection.execute(WAITS, where):
        waits[name][reason] = days
    best = _perfect(connection, now)
    where = [now.versions.prices, now.level]
    stocks = connection.execute(STOCKS, where).fetchall()
    [(last_date,)] = connection.execute(DATE, [*where, now.day]).fetchall()
    names = {slot: name for slot, _, name, *_ in stocks}
    traded = [Traded(name=names[slot], **traded_on(now, slot)) for slot in now.rows]
    worst = min(traded, key=lambda one: one.profit)
    score = score_of(now, totals)
    return Result(
        first_date=stocks[0][3],
        last_date=last_date,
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
        stocks=traded,
        day=now.day,
        stopped=now.day < DAYS,
        kept=ended[-1].passed,
        why=ended[-1].why,
        question=show_missed(connection, now),
        names=names,
        hearts=hearts_after(ended),
        worst=Worst(name=worst.name, profit=worst.profit) if worst.profit < 0 else None,
        **score.model_dump(),
    )


def score_of(done: Position, totals: dict[str, int]) -> LevelScore:
    race = {YOU: done.total} | {name: totals[name] for name in AIS}
    return LevelScore(
        level=done.step,
        practice=done.practice,
        profit=done.total - START_CASH,
        place=places(race)[YOU],
        beaten=sum(done.total > totals[name] for name in AIS),
    )


def totals_of(connection: psycopg.Connection, done: Position) -> dict[str, int]:
    """The bots and the simple players, on exactly the same prices and the same day."""
    where = [done.versions.ai, done.level]
    if done.day < DAYS:
        found = connection.execute(TOTALS_ON_DAY, [*where, done.day])
    else:
        found = connection.execute(TOTALS, [*where, done.round.round_id])
    totals = dict(found.fetchall())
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
