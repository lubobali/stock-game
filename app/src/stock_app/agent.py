"""The coach as an agent: the AI chooses itself which tool it needs, and when it knows enough.

The game does not use it: in the 20 cases it had fewer points than the simple way (evals/README.md).
"""

from collections.abc import Callable
from time import monotonic
from typing import NamedTuple

from psycopg_pool import ConnectionPool

from stock_app.ai import Ai, Message
from stock_app.coach import RULES, check, text_of
from stock_app.lesson import Lesson
from stock_app.position import Position
from stock_app.tools import LOOK, TOOLS, Tools

QUESTIONS = 4
SECONDS = 8  # After this time no new question is asked.
TOOL_RULES = f"""{RULES}

You get the facts only from your tools. First look at the trades. If the mistake is about a \
stock, then search an example for this stock and this day. Then write only the answer for the \
player. If a tool gives you a sentence to say word for word, then your answer is only this \
sentence."""


class Written(NamedTuple):
    """`wrong` is None if the page may show the text."""

    text: str | None
    wrong: str | None
    seconds: float
    steps: list[str]


def write_with_tools(
    ai: Ai,
    pool: ConnectionPool,
    now: Position,
    lesson: Lesson,
    clock: Callable[[], float] = monotonic,
) -> Written:
    start, tools = clock(), Tools(pool, now, lesson)

    def end(text: str | None, wrong: str | None) -> Written:
        return Written(text, wrong, clock() - start, tools.steps)

    messages: list[Message] = [
        {"role": "system", "content": TOOL_RULES},
        {"role": "user", "content": "Why did I lose?"},
    ]
    for _ in range(QUESTIONS):
        if clock() - start > SECONDS:
            return end(None, "slow")
        reply = ai.ask(messages, TOOLS)
        if reply.message is None:
            return end(None, reply.why)
        wishes = reply.message.get("tool_calls")
        if not wishes:
            text = text_of(reply.message)
            return end(text, check(text, tools.story()) if LOOK in tools.steps else "no look")
        try:
            answers = [
                {
                    "role": "tool",
                    "tool_call_id": wish["id"],
                    "content": tools.use(wish["function"]["name"], wish["function"]["arguments"]),
                }
                for wish in wishes
            ]
        except (LookupError, TypeError):
            return end(None, "form")
        messages += [{"role": "assistant", "content": "", "tool_calls": wishes}, *answers]
    return end(None, "too many questions")
