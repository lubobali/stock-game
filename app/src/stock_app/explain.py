"""The AI explains a similar moment from the past in two simple sentences.

It gets only the example and the numbers of the question: nothing else of the level, and nothing
that came later in it. Our code checks every word, and if anything is wrong nobody sees the text.
"""

from psycopg_pool import ConnectionPool

from stock_app.ai import Ai
from stock_app.ai_texts import Page
from stock_app.checked import problem
from stock_app.example import Moment, moment_on
from stock_app.position import Position
from stock_app.strict import Strict
from stock_app.words import checkable, moved, similar

RULES = """\
You explain an old example to a beginner in a stock game. Write exactly two short sentences in \
very simple English.
Sentence 1: what the old stock did then, and that the player's stock looks similar now.
Sentence 2: what the old stock did in the 10 days after.
Use only the facts below, with exactly the same numbers and the same verbs. "Fell" and "rose" are \
only for numbers that have this verb in the facts. Keep "moved ... on a normal day", \
"was ... below its highest price of a year" and "was traded ... times as much as usual" as they are.
Always say the name of the stock before its number.
No advice, nothing about the future, and no words like more, less, higher, better or not."""


class Explained(Strict):
    """None: the page shows our own sentences."""

    text: str | None


def explain_example(
    pool: ConnectionPool, ai: Ai, player: str, now: Position, day: int
) -> Explained:
    """No connection to the database is held while the AI thinks."""
    with pool.connection() as connection:
        moment = moment_on(connection, now, day)
    if moment is None:
        return Explained(text=None)
    page = Page(pool, player, now, day, "example")
    if not page.claim():
        saved = page.saved()
        # The check may be stricter now than on the day when this text was written.
        return Explained(text=saved[0] if saved and check(saved[0], moment) is None else None)
    text, wrong, seconds = write(ai, moment)
    page.save(text, wrong, seconds)
    return Explained(text=None if wrong else text)


def write(ai: Ai, moment: Moment) -> tuple[str | None, str | None, float]:
    """The text, what is wrong with it, and the seconds."""
    reply = ai.ask(
        [{"role": "system", "content": RULES}, {"role": "user", "content": told(moment)}]
    )
    if reply.message is None:
        return None, reply.why, reply.seconds
    content = reply.message.get("content")
    text = " ".join(content.split()) if isinstance(content, str) else ""
    return text, check(text, moment), reply.seconds


def told(moment: Moment) -> str:
    """All that the AI knows."""
    found = moment.found
    numbers = similar("The old stock", found.facts, "The player's stock", moment.now, moment.names)
    return (
        f"The old stock is {found.name}, in {found.date:%B %Y}."
        f" The player's stock is {moment.stock}.\n{numbers}\n"
        f"In the 10 days after, the old stock {moved(found.after)}."
    )


def check(text: str, moment: Moment) -> str | None:
    found = moment.found
    facts = checkable(found.name, found.facts, moment.names)
    facts += checkable(moment.stock, moment.now, moment.names)
    return problem(
        text,
        facts + moment.after,
        names=[found.name, moment.stock],
        phrases=[f"{found.date:%B %Y}"],
        must_tell=moment.after,
    )
