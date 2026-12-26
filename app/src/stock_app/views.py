"""What a player may know today. Only this file, history.py and results.py decide what is sent.

Every question to the database stops at today. The answers have fixed fields, so a new column can
never slip out. Money is in cents, and percents are in hundredths.
"""

from datetime import date
from fractions import Fraction

import psycopg
from stock_engine.results import held_profit, percent_return, places
from stock_engine.rounding import round_half_away

from stock_app.game import Position
from stock_app.history import Strict
from stock_app.market import DAYS, SLOTS, START_CASH, open_levels

DAYS_BEFORE = 30
YOU = "You"
AIS = ("ChatGPT", "Claude", "Grok", "DeepSeek")

NAMES = "SELECT slot, name FROM market.levels WHERE version = %s AND level = %s"
HISTORY = """
SELECT slot, array_agg(cents ORDER BY day) FROM market.level_prices
WHERE version = %s AND level = %s AND day BETWEEN %s AND %s GROUP BY slot
"""
DATE = """
SELECT DISTINCT date FROM market.level_prices WHERE version = %s AND level = %s AND day = %s
"""
CLUES = """
SELECT slot, low, high, activity, risk, risk_word FROM market.level_clues
WHERE version = %s AND level = %s AND day = %s
"""
AI_TOTALS = """
SELECT player, total FROM market.ai_days
WHERE version = %s AND level = %s AND day = %s AND player = ANY(%s)
"""
NEXT = "SELECT EXISTS (SELECT FROM market.ai_results WHERE version = %s AND level = %s)"


class Clues(Strict):
    """`activity` is None if the volume before today was 0."""

    low: int
    high: int
    activity: int | None
    risk: int
    risk_word: str


class Stock(Strict):
    """`history` has the 30 days before the level and the days up to today."""

    slot: str
    name: str
    price: int
    change: int
    history: list[int]
    clues: Clues
    shares: int
    average_paid: int | None
    value: int
    profit: int


class Racer(Strict):
    """The player or an AI. Equal totals share a place."""

    name: str
    total: int
    place: int


class Today(Strict):
    """A level that is being played."""

    level: int
    day: int
    last_day: int = DAYS
    date: date
    cash: int
    total: int
    profit: int
    percent: int
    stocks: list[Stock]
    race: list[Racer]
    more: bool  # Is there a next level? Like everything here, it stays the same until the end.


class Finished(Strict):
    """All finished levels together."""

    levels: int
    profit: int


class State(Strict):
    """`next_level` can be started now. `finished_level` is the last one that was played."""

    today: Today | None
    next_level: int | None
    finished_level: int | None
    scores: Finished | None


def show_state(connection: psycopg.Connection, now: Position | None, before: list[int]) -> State:
    """`before` has the money at the end of every level before this one."""
    playing = now is not None and not now.finished
    totals = [*before, now.total] if now and now.finished else before
    profit = sum(totals) - len(totals) * START_CASH
    return State(
        today=show_today(connection, now) if playing else None,
        next_level=next_level(connection, now),
        finished_level=None if playing or now is None else now.level,
        scores=Finished(levels=len(totals), profit=profit) if totals else None,
    )


def next_level(connection: psycopg.Connection, now: Position | None) -> int | None:
    if now is not None and not now.finished:
        return None
    done = now.level if now else 0
    ready = open_levels(connection)
    return done + 1 if ready and done < ready.levels else None


def show_today(connection: psycopg.Connection, now: Position) -> Today:
    if now.finished:
        raise ValueError("this level is over")
    where = [now.versions.prices, now.level]
    with connection.pipeline():  # All questions travel together.
        asked = [
            connection.execute(NAMES, where),
            connection.execute(HISTORY, [*where, 1 - DAYS_BEFORE, now.day]),
            connection.execute(DATE, [*where, now.day]),
            connection.execute(CLUES, [*where, now.day]),
            connection.execute(NEXT, [now.versions.ai, now.level + 1]),
            ask_ai_totals(connection, now),
        ]
    names, history, [(today,)], clues, [(more,)], ais = (one.fetchall() for one in asked)
    names, history = dict(names), dict(history)
    clues = {slot: rest for slot, *rest in clues}
    prices = now.round.prices_on(now.day)
    profits = held_profit(now.portfolio, prices)
    return Today(
        level=now.level,
        day=now.day,
        date=today,
        cash=now.portfolio.cash,
        total=now.total,
        profit=now.total - START_CASH,
        percent=hundredths(percent_return(now.total, START_CASH)),
        stocks=[
            Stock(
                slot=slot,
                name=names[slot],
                price=prices[slot],
                change=hundredths(percent_return(history[slot][-1], history[slot][-2])),
                history=history[slot],
                clues=Clues(**dict(zip(Clues.model_fields, clues[slot], strict=True))),
                shares=now.portfolio.shares(slot),
                average_paid=_cents(now.portfolio.average_paid(slot)),
                value=now.portfolio.shares(slot) * prices[slot],
                profit=round_half_away(profits[slot]),
            )
            for slot in SLOTS
        ],
        race=race_today(now.total, dict(ais)),
        more=more,
    )


def ask_ai_totals(connection: psycopg.Connection, now: Position) -> psycopg.Cursor:
    return connection.execute(AI_TOTALS, [now.versions.ai, now.level, now.day, list(AIS)])


def race_today(mine: int, found: dict[str, int]) -> list[Racer]:
    """Everybody's money at today's prices, best first. A trade doesn't change a total."""
    totals = {YOU: mine} | {name: found[name] for name in AIS}
    return [
        Racer(name=name, total=totals[name], place=place) for name, place in places(totals).items()
    ]


def _cents(exact: Fraction | None) -> int | None:
    return None if exact is None else round_half_away(exact)


def hundredths(percent: Fraction | None) -> int:
    assert percent is not None  # Only a start without money has no percent.
    return round_half_away(percent * 100)
