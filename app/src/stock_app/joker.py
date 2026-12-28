"""The Joker in a level: he asks, the question is saved, and the page gets it without the answer."""

from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import replace

import psycopg
from psycopg.types.json import Jsonb

from stock_app import cards
from stock_app.card_page import (
    MissedCard,
    ShownCard,
    Solved,
    show_card,
    show_missed_card,
    show_solved,
)
from stock_app.choice import choose
from stock_app.facts import read_facts
from stock_app.past import read_names, read_past
from stock_app.patterns import possible
from stock_app.position import Position
from stock_app.question import (
    TWO_HINTS,
    Asked,
    Clue,
    Kind,
    Look,
    Mine,
    Number,
    Question,
    ask,
    ask_one_of,
)
from stock_app.rules import CARDS
from stock_app.strict import Strict

SAVE = """
INSERT INTO game.questions (player, game, level, day, kind, clues, answer, card)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""
ANSWER = """
UPDATE game.questions SET given = %s, answered_at = now()
WHERE player = %s AND game = %s AND level = %s AND day = %s
"""
ASKED = "SELECT game = %s, kind, clues FROM game.questions WHERE player = %s"


class OneClue(Strict):
    number: Number
    look: Look


class Shown(Strict):
    """The question on the page. `numbers` has one number for each clue, by stock.

    They are in tenths of a percent, only the money of my own stocks is in cents. None: no number.
    """

    kind: Kind
    clues: list[OneClue]
    numbers: dict[str, list[int | None]]


class Missed(Shown):
    """After a wrong answer."""

    answer: str
    given: str


def ask_today(
    connection: psycopg.Connection, player: str, now: Position, pick: Callable[[int], int]
) -> Position:
    """If the Joker asks on this day, his question is made and saved. Not for a finished level."""
    if now.day not in now.joker_days:
        return now
    here, before, used = _asked(connection, player, now.game)
    question = (
        _card(connection, now, here, before, pick)
        or _two_hints(connection, now, used, pick)
        or _card(connection, now, here, before, pick, older=False)
    )
    if question is None:
        raise LookupError(f"level {now.level} has no question on day {now.day}")
    where = [player, now.game, now.level, now.day]
    card = Jsonb(cards.save(question.card)) if question.card else None
    saved = [question.kind, Jsonb(question.clues), question.answer, card]
    connection.execute(SAVE, where + saved)
    return replace(now, asked=(*now.asked, Asked(now.day, question, None)))


def _asked(
    connection: psycopg.Connection, player: str, game: int
) -> tuple[Counter[str], Counter[str], Counter[Clue]]:
    """The kinds of this game, the kinds of the older ones, and the clues of this game."""
    here, before, used = Counter(), Counter(), Counter()
    for this_game, kind, clues in connection.execute(ASKED, [game, player]):
        (here if this_game else before)[kind] += 1
        if this_game:
            used.update(Clue(*clue) for clue in clues)
    return here, before, used


def _card(
    connection: psycopg.Connection,
    now: Position,
    here: Counter[str],
    before: Counter[str],
    pick: Callable[[int], int],
    older: bool = True,
) -> Question | None:
    if now.rules < CARDS:
        return None
    prices = now.versions.prices
    mine = {slot: now.portfolio.shares(slot) for slot in now.rows}
    stocks = read_past(connection, prices, now.level, now.day)
    fair = possible(stocks, mine, read_names(connection, prices))
    card = choose(fair, here, before, now.stage, pick, older)
    return Question(card.kind, (), card.answer, card) if card else None


def _two_hints(
    connection: psycopg.Connection, now: Position, used: Counter[Clue], pick: Callable[[int], int]
) -> Question | None:
    facts = read_facts(connection, now.versions.prices, now.level, now.day)
    if now.rules < CARDS:
        return ask(now.day, facts, _mine(now), used, pick)
    return ask_one_of(TWO_HINTS, facts, {}, used, pick)


def save_answer(
    connection: psycopg.Connection, where: tuple[str, int, int], day: int, slot: str
) -> None:
    connection.execute(ANSWER, [slot, *where, day])


def show_question(connection: psycopg.Connection, now: Position) -> Shown | ShownCard | None:
    """The question that waits. Never with its answer."""
    if now.question is None:
        return None
    if now.question.card:
        return show_card(now.question.card)
    return Shown(**_shown(connection, now))


def show_right(now: Position, names: Mapping[str, str]) -> Solved | None:
    """The card of today, after its right answer. The page explains the older question itself."""
    today = [one for one in now.asked if one.day == now.day and one.given == one.question.answer]
    return show_solved(today[0].question.card, names) if today and today[0].question.card else None


def show_missed(
    connection: psycopg.Connection, now: Position, names: Mapping[str, str]
) -> Missed | MissedCard | None:
    """The question that ended this level."""
    return _show_mistake(connection, now, names) if now.wrong else None


def show_missed_today(
    connection: psycopg.Connection, now: Position, names: Mapping[str, str]
) -> Missed | MissedCard | None:
    """The wrong answer of today, if the level goes on."""
    today = now.asked and now.asked[-1].day == now.day and now.asked[-1]
    if not today or today.given in (None, today.question.answer):
        return None
    return _show_mistake(connection, now, names)


def _show_mistake(
    connection: psycopg.Connection, now: Position, names: Mapping[str, str]
) -> Missed | MissedCard:
    last = now.asked[-1]
    if last.question.card:
        return show_missed_card(last.question.card, last.given, names)
    return Missed(**_shown(connection, now), answer=last.question.answer, given=last.given)


def _shown(connection: psycopg.Connection, now: Position) -> dict:
    question = now.asked[-1].question
    if question.kind == "portfolio":
        money = {slot: own.shares * own.change for slot, own in _mine(now).items() if own.shares}
        numbers = {slot: [money.get(slot)] for slot in now.rows}
    else:
        facts = read_facts(connection, now.versions.prices, now.level, now.day)
        numbers = {
            slot: [getattr(facts[slot], clue.number) for clue in question.clues]
            for slot in now.rows
        }
    clues = [OneClue(number=clue.number, look=clue.look) for clue in question.clues]
    return {"kind": question.kind, "clues": clues, "numbers": numbers}


def _mine(now: Position) -> dict[str, Mine]:
    """The player's shares, and what one share won or lost today."""
    if not now.days:
        return {}
    today, before = now.round.prices_on(now.day), now.round.prices_on(now.day - 1)
    return {slot: Mine(now.portfolio.shares(slot), today[slot] - before[slot]) for slot in now.rows}
