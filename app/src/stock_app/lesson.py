"""Why was a life lost? Our own code finds the mistake. The AI may only say it in other words."""

from typing import Literal, NamedTuple

import psycopg

from stock_app.checked import Fact
from stock_app.example import numbers_of
from stock_app.facts import read_facts
from stock_app.joker import Missed, show_missed
from stock_app.market import AIS
from stock_app.position import Position
from stock_app.question import MOVES
from stock_app.results import totals_of
from stock_app.stocks import STOCKS, traded_on
from stock_app.words import all_of, checkable, dollars, fact_of, then

Reason = Literal["wrong_answer", "lost_most", "never_bought", "same_money", "bots_better"]

# These have no number and no stock, so the AI has to use them as they are.
WITHOUT_STOCK = {
    "never_bought": "You never bought a stock, so your money did not grow.",
    "same_money": "You had the same money as a bot, and that does not count as ahead.",
    "bots_better": "None of your stocks lost money, the bots were just better this time.",
}


class Asks(NamedTuple):
    """For which stock and day a similar moment is searched, and what must go the same way."""

    slot: str
    day: int
    numbers: list[str]
    moves: int = 1

    @property
    def same_way(self) -> list[str]:
        """The first `moves` of them. The other numbers only have to be close."""
        return [name for name in self.numbers if name in MOVES][: self.moves]


class Lesson(NamedTuple):
    """`names`, `facts`, `phrases` and `must_say` are for the check of an AI text."""

    reason: Reason
    slot: str | None
    text: str
    names: list[str]
    facts: list[Fact]
    phrases: list[str]
    must_say: list[str]
    asks: Asks | None


def find_lesson(connection: psycopg.Connection, now: Position) -> Lesson:
    """Of a try that is over and lost."""
    rows = connection.execute(STOCKS, [now.versions.prices, now.level]).fetchall()
    names = {slot: name for slot, _, name, *_ in rows}
    if now.wrong and now.asked[-1].question.card:
        return _wrong_card(connection, now, names)
    if missed := show_missed(connection, now, names):
        return _wrong_answer(missed, now.day, names)
    trades = {slot: traded_on(now, slot) for slot in now.rows}
    worst = min(trades, key=lambda slot: (trades[slot]["profit"], slot))
    if trades[worst]["profit"] < 0:
        return _lost_most(now, worst, names[worst], -trades[worst]["profit"])
    totals = totals_of(connection, now)
    if now.total in [totals[name] for name in AIS]:
        return _without_stock("same_money")
    traded = any(one["trades"] for one in trades.values())
    return _without_stock("bots_better" if traded else "never_bought")


def _wrong_answer(missed: Missed, day: int, names: dict[str, str]) -> Lesson:
    right, given = names[missed.answer], names[missed.given]
    clues = [clue.number for clue in missed.clues]
    said, facts = [], []
    for slot in (missed.answer, missed.given):
        name, numbers = names[slot], dict(zip(clues, missed.numbers[slot], strict=True))
        said.append(f"{name} {' and '.join(then(*one) for one in numbers.items())}.")
        facts += [fact for one in numbers.items() if (fact := fact_of(name, *one))]
    return Lesson(
        reason="wrong_answer",
        slot=missed.answer,
        text=f"You said {given}, but the right answer was {right}. {' '.join(said)}",
        names=[right, given],
        facts=facts,
        phrases=[f"day {day}"],
        must_say=[f"You said {given}", f"right answer was {right}"],
        asks=Asks(missed.answer, day, ["today" if name == "mine" else name for name in clues]),
    )


def _wrong_card(connection: psycopg.Connection, now: Position, names: dict[str, str]) -> Lesson:
    """The card itself is on the page already. Here are the numbers that an example has too."""
    _, question, given = now.asked[-1]
    card, answer = question.card, question.answer
    right, mine = names[answer], names[given]
    looks_at = numbers_of(question)
    found = read_facts(connection, now.versions.prices, now.level, now.day)
    facts = [
        fact for slot in (answer, given) for fact in checkable(names[slot], found[slot], looks_at)
    ]
    said = " ".join(f"{names[slot]} {all_of(found[slot], looks_at)}." for slot in (answer, given))
    reason = []  # For the AI: it has to say it, because there is no number that tells it.
    if card.kind == "concentration":
        reason, facts = [f"had the most money in {right}"], []
        said = f"Of your stocks, you {reason[0]}."
    elif card.kind == "diversification":
        reason, facts = [f"{right} and {card.company} are in the same business"], []
        said = f"{reason[0]}."
    elif card.kind == "52-week low":
        reason = [f"{right} was almost at its lowest price of a year"]
        said = f"{reason[0]}, and it {all_of(found[answer], looks_at)}."
    return Lesson(
        reason="wrong_answer",
        slot=answer,
        text=f"You said {mine}, but the right answer was {right}. {said}",
        names=[right, mine, *([card.company] if card.company else [])],
        facts=facts,
        phrases=[f"day {now.day}"],
        must_say=[f"You said {mine}", f"right answer was {right}", *reason],
        asks=Asks(answer, now.day, looks_at, moves=len(looks_at)),
    )


def _lost_most(now: Position, slot: str, name: str, lost: int) -> Lesson:
    first = next(at for at, day in enumerate(now.days, 1) if day.portfolio.shares(slot))
    return Lesson(
        reason="lost_most",
        slot=slot,
        text=f"{name} cost you the most: {dollars(lost)}. You bought it first on day {first}.",
        names=[name],
        facts=[Fact(name, dollars(lost), -1, None)],
        phrases=[f"day {first}"],
        must_say=[name, dollars(lost)],
        asks=Asks(slot, first, ["week"]),
    )


def _without_stock(reason: Reason) -> Lesson:
    text = WITHOUT_STOCK[reason]
    return Lesson(reason, None, text, [], [], [text], [text], None)
