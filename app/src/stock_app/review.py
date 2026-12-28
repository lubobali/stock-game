"""The whole lost level as facts, for the coach. Python measures all of it, and the AI only chooses.

It ends on the day when the level ended. No later price is read, and nothing says what the player
could have bought instead: nobody could know that.
"""

from fractions import Fraction
from itertools import pairwise
from typing import NamedTuple

import psycopg
from stock_engine.rounding import round_half_away

from stock_app.checked import Fact
from stock_app.facts import percent, read_facts
from stock_app.lesson import Lesson, find_lesson
from stock_app.market import AIS, SLOTS, START_CASH
from stock_app.position import Position
from stock_app.results import totals_of
from stock_app.rules import DANGER_LINE, GOES_ON, Why
from stock_app.stocks import STOCKS, traded_on
from stock_app.words import dollars
from stock_app.words import percent as in_percent


class Held(NamedTuple):
    """One stock that the player had. Money is in cents, and `moved` and `week` in tenths.

    `most` is the biggest part of the money that was in it, in percent, right after buying on day
    `most_on`. `moved` is the price from the first buy to `until`, the last day with shares.
    `week` is what the price did in the week before the first buy. `later` is what it did after the
    last sale, None if there are shares left.
    """

    name: str
    buys: tuple[int, ...]
    sells: tuple[int, ...]
    until: int
    most: int
    most_on: int
    moved: int
    week: int
    profit: int
    later: int | None


class Missed(NamedTuple):
    """A wrong answer of this level."""

    day: int
    given: str
    right: str


class Review(NamedTuple):
    """`cash` is the part of the money that was not in stocks, in percent, on a normal day.

    `lesson` has the numbers of the last wrong answer, if that ended the level. By older rules it
    did not have to be the last life. `bots` is only there if the level was lost on day 30: in the
    other ways to lose they don't matter.
    """

    why: Why
    day: int
    total: int
    held: list[Held]
    missed: list[Missed]
    lesson: Lesson | None
    last_life: bool
    cash: int
    bots: dict[str, int]
    need: int

    @property
    def losers(self) -> list[Held]:
        """The biggest loss first."""
        return sorted((one for one in self.held if one.profit < 0), key=lambda one: one.profit)

    @property
    def ahead_of(self) -> int:
        """How many bots had less money."""
        return sum(total < self.total for total in self.bots.values())

    @property
    def behind(self) -> int:
        """How many bots had more money."""
        return sum(total > self.total for total in self.bots.values())

    @property
    def facts(self) -> list[Fact]:
        """Every number that may be in the answer, and to whom it belongs."""
        found = [
            Fact("you", dollars(START_CASH), 0, None),
            Fact("you", dollars(self.total), 0, None),
            Fact("you", dollars(DANGER_LINE), 0, None),
            Fact("you", f"{self.cash}%", 0, None),
        ]
        if self.total != START_CASH:
            way = 1 if self.total > START_CASH else -1
            found.append(Fact("you", dollars(self.total - START_CASH), way, None))
        found += [Fact(name, dollars(total), 0, None) for name, total in self.bots.items()]
        if self.bots:
            counts = {self.ahead_of, self.behind, 4, self.need}
            found += [Fact("you", str(count), 0, None) for count in sorted(counts)]
        found += self.lesson.facts if self.lesson else []
        for one in self.held:
            found.append(Fact(one.name, f"{one.most}%", 0, None))
            moves = ((one.profit, dollars, None), (one.moved, in_percent, None))
            for number, words, time in (*moves, (one.later or 0, in_percent, None)):
                if number:
                    found.append(Fact(one.name, words(number), 1 if number > 0 else -1, time))
            if one.week:
                way = 1 if one.week > 0 else -1
                found.append(Fact(one.name, in_percent(one.week), way, "week"))
        return found


def read_review(connection: psycopg.Connection, now: Position, why: Why, need: int) -> Review:
    """Of a try that is over and lost. `need`: so many bots had to be behind."""
    rows = connection.execute(STOCKS, [now.versions.prices, now.level]).fetchall()
    names = {slot: name for slot, _, name, *_ in rows}
    held = [_held(connection, now, slot, names[slot]) for slot in SLOTS if _days(now, slot)]
    totals = totals_of(connection, now) if why == "bots" else {}
    return Review(
        why=why,
        day=now.day,
        total=now.total,
        held=held,
        missed=[
            Missed(one.day, names[one.given], names[one.question.answer])
            for one in now.asked
            if one.given not in (None, one.question.answer)
        ],
        lesson=find_lesson(connection, now) if why == "question" else None,
        last_life=why == "question" and now.rules >= GOES_ON,
        cash=_cash(now),
        bots={name: totals[name] for name in AIS} if totals else {},
        need=need,
    )


def _days(now: Position, slot: str) -> list[tuple[int, int]]:
    """The days with an order, and by how many shares it changed."""
    shares = [0, *(day.portfolio.shares(slot) for day in now.days)]
    changes = enumerate((after - before for before, after in pairwise(shares)), 1)
    return [(day, change) for day, change in changes if change]


def _held(connection: psycopg.Connection, now: Position, slot: str, name: str) -> Held:
    orders = _days(now, slot)
    buys = tuple(day for day, change in orders if change > 0)
    sells = tuple(day for day, change in orders if change < 0)
    left = now.portfolio.shares(slot)
    until = now.day if left else sells[-1]
    price = {day: now.round.prices_on(day)[slot] for day in {buys[0], until, now.day}}
    most, most_on = max((_part(now, slot, day), -day) for day in buys)
    week = read_facts(connection, now.versions.prices, now.level, buys[0])[slot].week
    return Held(
        name=name,
        buys=buys,
        sells=sells,
        until=until,
        most=most,
        most_on=-most_on,
        moved=percent(price[buys[0]], price[until]),
        week=week or 0,
        profit=traded_on(now, slot)["profit"],
        later=None if left else percent(price[until], price[now.day]),
    )


def _part(now: Position, slot: str, day: int) -> int:
    """How much of the money was in this stock after the orders of this day."""
    after, prices = now.days[day - 1].portfolio, now.round.prices_on(day)
    return round_half_away(Fraction(100 * after.shares(slot) * prices[slot], after.total(prices)))


def _cash(now: Position) -> int:
    parts = [
        Fraction(100 * day.portfolio.cash, day.portfolio.total(now.round.prices_on(number)))
        for number, day in enumerate(now.days, 1)
        if number <= now.day
    ]
    return round_half_away(sum(parts, Fraction(0)) / len(parts)) if parts else 100
