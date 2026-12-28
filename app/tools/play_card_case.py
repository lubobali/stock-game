"""The 10 cases for the new questions: one wrong answer of each kind, in the made-up market.

They were written before the code that explains these answers, and they must not change after it.
"""

import json
from pathlib import Path
from typing import NamedTuple

import psycopg
from play_case import Case, Old, fill_library
from psycopg.types.json import Jsonb
from stock_engine.play import Order

from stock_app import cards
from stock_app.game import Games
from stock_app.past import read_names, read_past
from stock_app.patterns import possible
from stock_app.position import Position

FILE = Path(__file__).parents[1] / "evals" / "card_cases.json"
# The made-up market has no moment for these, so their cards have no numbers.
WITHOUT_NUMBERS = {"uptrend", "diversification", "weekly return"}
ASK = """
UPDATE game.questions SET kind = %s, clues = '[]', answer = %s, card = %s
WHERE player = %s AND given IS NULL
"""


class CardCase(NamedTuple):
    id: int
    kind: cards.Kind
    day: int
    answer: str
    given: str
    company: str | None
    lesson: str
    same_way: list[str]
    library: list[Old]
    example: str | None


def read_card_cases() -> list[CardCase]:
    return [
        CardCase(**one | {"library": [Old(**old) for old in one["library"]]})
        for one in json.loads(FILE.read_text())
    ]


def _card(connection: psycopg.Connection, case: CardCase, now: Position) -> cards.Card:
    if case.kind in WITHOUT_NUMBERS:
        words, cells = cards.WORDS[case.kind], dict.fromkeys(now.rows, ())
        return cards.Card(case.kind, words, cells, case.answer, company=case.company)
    prices = now.versions.prices
    mine = {slot: now.portfolio.shares(slot) for slot in now.rows}
    stocks = read_past(connection, prices, now.level, now.day)
    [card] = [
        card
        for card in possible(stocks, mine, read_names(connection, prices))
        if (card.kind, card.answer) == (case.kind, case.answer)
    ]
    return card


def ask_case(games: Games, connection: psycopg.Connection, case: CardCase, player: str) -> Position:
    """The question of this case waits. The real game has saved it instead of its own one."""
    now = games.start(player, 1)
    now = games.play(
        player, 1, 1, [Order(s, "buy", n) for s, n in (("A", 10), ("C", 10), ("E", 12))]
    )
    while now.day < case.day:
        if now.question:
            now = games.answer(player, 1, now.day, now.question.answer)
        now = games.skip(player, 1, now.day)
    card = _card(connection, case, now)
    saved = [case.kind, case.answer, Jsonb(cards.save(card)), player]
    assert connection.execute(ASK, saved).rowcount == 1
    asked = (case.answer, case.day)
    library = Case(**dict.fromkeys(Case._fields) | {"library": case.library, "asks": asked})
    fill_library(connection, library, 1)
    return games.position(player)
