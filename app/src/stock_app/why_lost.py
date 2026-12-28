""" "Why did I lose?" after a wrong answer to the Joker: one question to the AI for each lost try.

The text is saved with its keys, so today's check reads it again before anybody sees it.
"""

from psycopg_pool import ConnectionPool

from stock_app.ai import Ai
from stock_app.ai_texts import Page
from stock_app.position import Position
from stock_app.talk import Coached
from stock_app.teacher import read, teach
from stock_app.why_parts import WhyWrong
from stock_app.why_wrong import read_why_wrong

# Saved with a text of the teacher. The older texts of the coach have another word there.
TEACHER = ["teacher"]


def explain_answer(pool: ConnectionPool, ai: Ai | None, player: str, now: Position) -> Coached:
    with pool.connection() as connection:
        why = read_why_wrong(connection, now)
    if ai is None:
        return _shown(None, why)
    # No connection is held while the AI thinks.
    page = Page(pool, player, now, now.day, "coach")
    if not page.claim():
        saved = page.saved()
        return _shown(saved[0] if saved and saved[1] == TEACHER else None, why)
    text, wrong, seconds = teach(ai, why)
    page.save(text, wrong, seconds, TEACHER)
    return _shown(text, why)


def _shown(answer: str | None, why: WhyWrong) -> Coached:
    text, wrong = read(answer, why) if answer else ("", "empty")
    return Coached(text=why.text if wrong else text, ai=wrong is None, steps=[], tip=why.tip)
