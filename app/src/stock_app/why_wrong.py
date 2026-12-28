"""Why was the last answer to the Joker wrong? The question, the numbers that decide, and why."""

import psycopg

from stock_app.joker import show_missed, show_missed_today
from stock_app.position import Position
from stock_app.stocks import STOCKS
from stock_app.why_card import why_card
from stock_app.why_hints import why_hints
from stock_app.why_parts import WhyWrong


def read_why_wrong(connection: psycopg.Connection, now: Position) -> WhyWrong:
    """Of the wrong answer that ended this level, or of the one today, if the level goes on."""
    rows = connection.execute(STOCKS, [now.versions.prices, now.level]).fetchall()
    names = {slot: name for slot, _, name, *_ in rows}
    missed = show_missed(connection, now, names) or show_missed_today(connection, now, names)
    if missed is None:
        raise LookupError("no wrong answer")
    last = now.asked[-1]
    if last.question.card:
        return why_card(last.question.card, last.given, names)
    return why_hints(missed, names)
