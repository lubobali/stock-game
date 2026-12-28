"""Why was the last answer to the Joker wrong? The question, the numbers that decide, and why."""

import psycopg

from stock_app.joker import Missed, show_missed
from stock_app.position import Position
from stock_app.stocks import STOCKS
from stock_app.why_card import why_card
from stock_app.why_hints import why_hints
from stock_app.why_parts import WhyWrong


def read_why_wrong(connection: psycopg.Connection, now: Position) -> WhyWrong:
    """Of a level that ended with a wrong answer."""
    rows = connection.execute(STOCKS, [now.versions.prices, now.level]).fetchall()
    names = {slot: name for slot, _, name, *_ in rows}
    last = now.asked[-1]
    if last.question.card:
        return why_card(last.question.card, last.given, names)
    missed = show_missed(connection, now, names)
    if not isinstance(missed, Missed):
        raise LookupError("this level did not end with a wrong answer")
    return why_hints(missed, names)
