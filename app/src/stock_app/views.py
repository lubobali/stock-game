"""What a player may know today. Only this file, state.py, joker.py, history.py and
results.py decide what is sent.

Every question to the database stops at today. The answers have fixed fields, so a new column can
never slip out. Money is in cents, and percents are in hundredths.
"""

from datetime import date
from fractions import Fraction

import psycopg
from stock_engine.results import held_profit, percent_return, places
from stock_engine.rounding import round_half_away

from stock_app.card_page import MissedCard, ShownCard, Solved
from stock_app.joker import Missed, Shown, show_missed_today, show_question, show_right
from stock_app.market import AIS, DAYS, START_CASH
from stock_app.position import Position, skip_days
from stock_app.rules import CLOSE, DANGER_LINE, bots_to_beat
from stock_app.strict import Strict

YOU = "You"

NAMES = "SELECT slot, name FROM market.levels WHERE version = %s AND level = %s"
# On the first day of a level it is the day before the level.
YESTERDAY = (
    "SELECT slot, cents FROM market.level_prices WHERE version = %s AND level = %s AND day = %s"
)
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


class Clues(Strict):
    """`activity` is None if the volume before today was 0."""

    low: int
    high: int
    activity: int | None
    risk: int
    risk_word: str


class OnlyPrice(Strict):
    """While a question waits. The other numbers could give its answer away."""

    slot: str
    name: str
    price: int


class Stock(OnlyPrice):
    """`moved` and `change`: the price of today against yesterday, in cents and in percent."""

    moved: int
    change: int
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
    `step` is the number of the try, and `level` the level on the page.
    `bots`: how many must have less money on the last day. `beaten`: how many have less today.
    `question`: the Joker waits for an answer. Until then nobody can trade or go on.
    `solved`: what the Joker explains, after the right answer of today.
    `missed`: the same after a wrong one, if the level goes on.
    `skip`: how many days a skip takes now.
    """

    game: int
    step: int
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
    bots: int
    beaten: int
    stocks: list[Stock] | list[OnlyPrice]
    race: list[Racer]
    question: Shown | ShownCard | None
    solved: Solved | None
    missed: Missed | MissedCard | None
    skip: int


def show_today(connection: psycopg.Connection, now: Position) -> Today:
    if now.finished:
        raise ValueError("this level is over")
    where = [now.versions.prices, now.level]
    with connection.pipeline():  # All questions travel together.
        asked = [
            connection.execute(NAMES, where),
            connection.execute(YESTERDAY, [*where, now.day - 1]),
            connection.execute(DATE, [*where, now.day]),
            connection.execute(CLUES, [*where, now.day]),
            ask_ai_totals(connection, now),
        ]
    names, yesterday, [(today,)], clues, ais = (one.fetchall() for one in asked)
    names, yesterday = dict(names), dict(yesterday)
    clues = {slot: rest for slot, *rest in clues}
    prices = now.round.prices_on(now.day)
    profits = held_profit(now.portfolio, prices)
    ais = dict(ais)
    left = max(0, now.total - DANGER_LINE)
    return Today(
        game=now.game,
        step=now.step,
        level=now.stage,
        practice=now.practice,
        day=now.day,
        date=today,
        cash=now.portfolio.cash,
        total=now.total,
        profit=now.total - START_CASH,
        percent=hundredths(percent_return(now.total, START_CASH)),
        left=left,
        close=left < CLOSE,
        bots=bots_to_beat(now.stage),
        beaten=sum(total < now.total for total in ais.values()),
        stocks=[OnlyPrice(slot=slot, name=names[slot], price=prices[slot]) for slot in now.rows]
        if now.question
        else [
            Stock(
                slot=slot,
                name=names[slot],
                price=prices[slot],
                moved=prices[slot] - yesterday[slot],
                change=hundredths(percent_return(prices[slot], yesterday[slot])),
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
        solved=show_right(now, names),
        missed=show_missed_today(connection, now, names),
        skip=skip_days(now),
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
