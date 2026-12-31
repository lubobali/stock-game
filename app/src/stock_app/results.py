"""The result of one finished level. Money is in cents, and percents are in hundredths."""

from datetime import date
from fractions import Fraction

import psycopg
from stock_engine.results import places

from stock_app.card_page import MissedCard
from stock_app.joker import Missed, show_missed
from stock_app.market import AIS, DAYS, START_CASH
from stock_app.position import Position
from stock_app.rules import Ended, Why, bots_to_beat, hearts_after
from stock_app.stocks import STOCKS, Traded, traded_on
from stock_app.strict import Strict
from stock_app.views import DATE, YOU, hundredths

NOTHING, RANDOM = "Do nothing", "Random"  # Two players without any AI, only to compare

# The bots really played. Each of the four AIs was asked on days 1 to 29 of every level, before
# the level went into the game. The answers are saved, and the pipeline plays them again with the
# engine before they come into these tables. Nothing here is made up, and no AI plays now.
# The list of all answers: players/proof/bot_answers.csv.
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
    """`possible` is the part of the best possible profit. Only a player with a profit has it, and
    only after all 30 days.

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


class LevelScore(Strict):
    """One finished try. `step` is its number, and `level` the level on the page.

    `practice`: seen before in an older game. `passed` is None if it was played by older rules.
    """

    step: int
    level: int
    practice: bool
    passed: bool | None
    profit: int
    place: int
    beaten: int


class Result(LevelScore):
    """`day` is 30, or the day when it was stopped. `hearts` were left after this level.

    `bots`: how many had to be beaten. `why` says how the heart was lost, and `question` is the one
    with the wrong answer. `best` is for all 30 days, so a level that was stopped has none.
    """

    first_date: date
    last_date: date
    total: int
    cash: int
    bots: int | None
    best: int | None
    do_nothing: int
    random: int
    race: list[Runner]
    stocks: list[Traded]
    day: int
    stopped: bool
    why: Why | None
    question: Missed | MissedCard | None
    names: dict[str, str]
    hearts: int
    worst: Worst | None


def show_result(connection: psycopg.Connection, now: Position, ended: list[Ended]) -> Result:
    """`ended` has all levels up to this one."""
    totals = totals_of(connection, now)
    race = {YOU: now.total} | {name: totals[name] for name in AIS}
    waits = {name: {} for name in race}
    where = [now.versions.ai, now.level, now.day, list(AIS)]
    for name, reason, days in connection.execute(WAITS, where):
        waits[name][reason] = days
    best = _perfect(connection, now) if now.day == DAYS else None
    where = [now.versions.prices, now.level]
    stocks = connection.execute(STOCKS, where).fetchall()
    [(last_date,)] = connection.execute(DATE, [*where, now.day]).fetchall()
    names = {slot: name for slot, _, name, *_ in stocks}
    traded = [Traded(name=names[slot], **traded_on(now, slot)) for slot in now.rows]
    worst = min(traded, key=lambda one: one.profit)
    end = ended[-1]
    score = score_of(now, totals, end)
    return Result(
        first_date=stocks[0][3],
        last_date=last_date,
        total=now.total,
        cash=now.portfolio.cash,
        bots=None if now.old else bots_to_beat(now.stage),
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
        why=end.why,
        question=show_missed(connection, now, names),
        names=names,
        hearts=hearts_after(ended),
        worst=Worst(name=worst.name, profit=worst.profit) if worst.profit < 0 else None,
        **score.model_dump(),
    )


def score_of(done: Position, totals: dict[str, int], end: Ended) -> LevelScore:
    race = {YOU: done.total} | {name: totals[name] for name in AIS}
    return LevelScore(
        step=done.step,
        level=done.stage,
        passed=end.passed,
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


def _possible(total: int, best: int | None) -> int | None:
    """Only the best result itself is 100%."""
    if best is None or total <= START_CASH or best <= START_CASH:
        return None
    part = hundredths(Fraction(100 * (total - START_CASH), best - START_CASH))
    return part if total == best else min(part, 9_999)
