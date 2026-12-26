"""What a player may know today. Only this file, history.py and results.py decide what is sent.

Every question to the database stops at today. The answers have fixed fields, so a new column can
never slip out. Money is in cents, and percents are in hundredths.
"""

from datetime import date
from fractions import Fraction

import psycopg
from stock_engine.results import held_profit, percent_return, places
from stock_engine.rounding import round_half_away

from stock_app.joker import Shown, show_question
from stock_app.market import AIS, DAYS, START_CASH, open_levels
from stock_app.position import Position, skip_days
from stock_app.rules import (
    BOTS_TO_BEAT,
    CLOSE,
    DANGER_LINE,
    HEARTS,
    PROFIT,
    Ended,
    Over,
    hearts_after,
    how_it_ended,
    reaches_goal,
)
from stock_app.strict import Strict

DAYS_BEFORE = 30
YOU = "You"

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
    """A level that is being played.

    `left` is the money above the danger line, and `close` means that it is only a little.
    `practice`: the player has seen these prices in an older game.
    `goal`: would the player keep the heart if the level ended today?
    `question`: the Joker waits for an answer. Until then nobody can trade or go on.
    `skip`: how many days a skip takes now.
    """

    game: int
    level: int
    practice: bool
    day: int
    last_day: int = DAYS
    date: date
    cash: int
    total: int
    profit: int
    percent: int
    left: int
    close: bool
    goal: bool
    stocks: list[Stock]
    race: list[Racer]
    question: Shown | None
    skip: int
    more: bool  # Is there a next level? Like everything here, it stays the same until the end.


class Finished(Strict):
    """All finished levels of this game together."""

    levels: int
    profit: int


class Rules(Strict):
    """For the texts of the page, so every number stands only in rules.py."""

    hearts: int = HEARTS
    line: int = DANGER_LINE
    bots: int = BOTS_TO_BEAT
    profit: int = PROFIT
    first_buy: int


class State(Strict):
    """`next_level` of `next_game` can be started now. `finished_level` was played last.

    `over`: all hearts of this game are lost, or all its levels are finished with a heart left, or
    it was played by older rules.
    """

    game: int
    over: Over | None
    today: Today | None
    next_game: int
    next_level: int | None
    finished_level: int | None
    scores: Finished | None
    hearts: int
    rules: Rules


def show_state(
    connection: psycopg.Connection, now: Position | None, ended: list[Ended], first_buy: int
) -> State:
    """`ended` has every level that is over, also `now` if it is."""
    playing = now is not None and now.playing
    game, step = (now.game, now.step) if now else (1, 0)
    ready = None if playing else open_levels(connection)
    levels = ready.levels if ready else 0
    over = None if playing else "old" if now and now.old else how_it_ended(ended, levels)
    following = 1 if over else step + 1
    return State(
        game=game,
        over=over,
        today=show_today(connection, now) if playing else None,
        next_game=game + 1 if over else game,
        next_level=following if following <= levels else None,
        finished_level=step if now and now.finished else None,
        scores=finished(ended) if ended else None,
        hearts=hearts_after(ended),
        rules=Rules(first_buy=first_buy),
    )


def finished(ended: list[Ended]) -> Finished:
    return Finished(levels=len(ended), profit=sum(level.total - START_CASH for level in ended))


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
            connection.execute(NEXT, [now.versions.ai, now.step + 1]),
            ask_ai_totals(connection, now),
        ]
    names, history, [(today,)], clues, [(more,)], ais = (one.fetchall() for one in asked)
    names, history = dict(names), dict(history)
    clues = {slot: rest for slot, *rest in clues}
    prices = now.round.prices_on(now.day)
    profits = held_profit(now.portfolio, prices)
    ais = dict(ais)
    left = max(0, now.total - DANGER_LINE)
    return Today(
        game=now.game,
        level=now.step,
        practice=now.practice,
        day=now.day,
        date=today,
        cash=now.portfolio.cash,
        total=now.total,
        profit=now.total - START_CASH,
        percent=hundredths(percent_return(now.total, START_CASH)),
        left=left,
        close=left < CLOSE,
        goal=reaches_goal(now.total, sum(total < now.total for total in ais.values())),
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
            for slot in now.rows
        ],
        race=race_today(now.total, ais),
        question=show_question(connection, now),
        skip=skip_days(now.day),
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
