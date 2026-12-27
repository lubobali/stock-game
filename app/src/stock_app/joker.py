"""The Joker in a level: he asks, the question is saved, and the page gets it without the answer."""

from collections import Counter
from collections.abc import Callable
from dataclasses import replace

import psycopg
from psycopg.types.json import Jsonb

from stock_app.facts import read_facts
from stock_app.position import Position
from stock_app.question import Asked, Clue, Kind, Look, Mine, Number, ask
from stock_app.strict import Strict

SAVE = """
INSERT INTO game.questions (player, game, level, day, kind, clues, answer)
VALUES (%s, %s, %s, %s, %s, %s, %s)
"""
ANSWER = """
UPDATE game.questions SET given = %s, answered_at = now()
WHERE player = %s AND game = %s AND level = %s AND day = %s
"""
CLUES_OF_GAME = "SELECT clues FROM game.questions WHERE player = %s AND game = %s"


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
    facts = read_facts(connection, now.versions.prices, now.level, now.day)
    used: Counter[Clue] = Counter()
    for (clues,) in connection.execute(CLUES_OF_GAME, [player, now.game]):
        used.update(Clue(*clue) for clue in clues)
    question = ask(now.day, facts, _mine(now), used, pick)
    if question is None:
        raise LookupError(f"level {now.level} has no question on day {now.day}")
    where = [player, now.game, now.level, now.day]
    connection.execute(SAVE, [*where, question.kind, Jsonb(question.clues), question.answer])
    return replace(now, asked=(*now.asked, Asked(now.day, question, None)))


def save_answer(
    connection: psycopg.Connection, where: tuple[str, int, int], day: int, slot: str
) -> None:
    connection.execute(ANSWER, [slot, *where, day])


def show_question(connection: psycopg.Connection, now: Position) -> Shown | None:
    """The question that waits. Never with its answer."""
    return Shown(**_shown(connection, now)) if now.question else None


def show_missed(connection: psycopg.Connection, now: Position) -> Missed | None:
    """The question that ended this level."""
    if not now.wrong:
        return None
    last = now.asked[-1]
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
