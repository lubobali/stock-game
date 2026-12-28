"""The Joker answers "Why did I lose?" after a lost life.

Our own code finds the mistake (lesson.py) and a similar moment from the past (example.py). The AI
says it in simple words, and every word is checked. Without the AI our own sentences come.
"""

from typing import NamedTuple

import psycopg
from psycopg_pool import ConnectionPool

from stock_app.ai import Ai, Message
from stock_app.ai_texts import Page
from stock_app.checked import Fact, problem
from stock_app.example import Moment, find, name_of
from stock_app.facts import read_facts
from stock_app.lesson import Lesson, find_lesson
from stock_app.position import Position
from stock_app.strict import Strict
from stock_app.words import all_of, checkable, moved

LONGEST = 420
RULES = """\
You are the coach in a stock game for beginners. The player lost a life and asks: "Why did I lose?"
Answer in two to four short sentences in very simple English. Speak to the player as "you".
First say the mistake. Then, if there is an old example, say what the old stock did then, and what \
it did in the 10 days after.
Use only the facts below, with exactly the same numbers and the same verbs. "Fell" and "rose" are \
only for numbers that have this verb in the facts. A money amount is what a stock cost the player, \
never its price. Always say the name of the stock before its number.
No advice, nothing about the future, and no words like more, less, higher, better or not.

Two sample answers, with made-up stocks:
Blue Kite cost you $12.34. You bought it on day 4, after it fell 1.1% that week. Red Pine looked \
similar in March 2011: it fell 1.2% that week. In the 10 days after, Red Pine rose 0.7%.
You said Blue Kite, but the right answer was Red Pine. Red Pine moved 0.4% on a normal day. Gray \
Owl looked similar in June 2012: it moved 0.5% on a normal day. In the 10 days after, Gray Owl \
fell 2.2%."""
# The AI may say these without a number.
LOST = ["you lost because", "so you lost", "you lost a life", "why you lost"]


class Coached(Strict):
    """`ai`: the text is from the AI. `steps` is what it did to find the answer."""

    text: str
    ai: bool
    steps: list[str]


class Story(NamedTuple):
    """All that the coach may use. `moment` is None if nothing in the past was similar."""

    lesson: Lesson
    moment: Moment | None

    @property
    def text(self) -> str:
        """Our own sentences."""
        if self.moment is None:
            return self.lesson.text
        old, *_, names = self.moment
        return (
            f"{self.lesson.text} A similar moment was {old.name} in {old.date:%B %Y}."
            f" It {all_of(old.facts, names)}, and it {moved(old.after)} in the 10 days after."
        )


def read_story(connection: psycopg.Connection, now: Position) -> Story:
    lesson = find_lesson(connection, now)
    if lesson.asks is None:
        return Story(lesson, None)
    slot, day, numbers, _ = lesson.asks
    found = find(connection, now, slot, day, lesson.asks.same_way)
    if found is None:
        return Story(lesson, None)
    asked = read_facts(connection, now.versions.prices, now.level, day)[slot]
    return Story(lesson, Moment(found, name_of(connection, now, slot), asked, numbers))


def coach(pool: ConnectionPool, ai: Ai, player: str, now: Position) -> Coached:
    """One question to the AI for each lost try. No connection is held while it thinks."""
    with pool.connection() as connection:
        story = read_story(connection, now)
    page = Page(pool, player, now, now.day, "coach")
    if not page.claim():
        saved = page.saved()
        # The check may be stricter now than on the day when this text was written.
        if saved is None or check(saved[0], story):
            return _own(story)
        return Coached(text=saved[0], ai=True, steps=saved[1])
    text, wrong, seconds = write(ai, story)
    page.save(text, wrong, seconds)
    return _own(story) if wrong or text is None else Coached(text=text, ai=True, steps=[])


def _own(story: Story) -> Coached:
    return Coached(text=story.text, ai=False, steps=[])


def write(ai: Ai, story: Story) -> tuple[str | None, str | None, float]:
    """The text, what is wrong with it, and the seconds."""
    reply = ai.ask([{"role": "system", "content": RULES}, {"role": "user", "content": told(story)}])
    if reply.message is None:
        return None, reply.why, reply.seconds
    text = text_of(reply.message)
    return text, check(text, story), reply.seconds


def text_of(message: Message) -> str:
    content = message.get("content")
    return " ".join(content.split()) if isinstance(content, str) else ""


def told(story: Story) -> str:
    """All that the AI knows, and the words that the check wants to see."""
    lesson, moment = story
    if lesson.slot is None:
        return f'Answer only with this sentence, word for word: "{lesson.text}"'
    lines = [lesson.text]
    if moment:
        _, stock, asked, names = moment
        if lesson.reason == "lost_most":
            week = all_of(asked, names)
            lines.append(f"Before that, in the week up to day {lesson.asks.day}, {stock} {week}.")
        lines += example_lines(moment)[0]
    words = ", ".join(_must_say(story)).replace("$", "cost you $")
    lines.append(f"These words must be in your answer: {words}.")
    return "\n".join(lines)


def example_lines(moment: Moment) -> tuple[list[str], list[str]]:
    """The example for the AI, and the words that must be in its answer."""
    old, *_, names = moment
    lines = [
        f"The old example is {old.name} in {_month(moment)}. It {all_of(old.facts, names)}.",
        f"In the 10 days after, {old.name} {moved(old.after)}.",
    ]
    return lines, [old.name, _month(moment)]


def _must_say(story: Story) -> list[str]:
    """The mistake, and that the example is from the past."""
    lesson, moment = story
    old = example_lines(moment)[1] if moment else []
    return [*lesson.must_say, *old]


def _month(moment: Moment) -> str:
    return f"{moment.found.date:%B %Y}"


def check(text: str, story: Story) -> str | None:
    if text.lower().count("right answer") > 1:
        return "twice"  # Only one stock was right.
    if any(f"bought {name} cost" in text for name in story.lesson.names):
        return "grammar"  # The AI writes "You bought Ford cost you $5" now and then.
    lesson, moment = story
    facts: list[Fact] = list(lesson.facts)
    phrases = [*lesson.phrases, *LOST]
    names = [*lesson.names]
    after = []
    if moment:
        old, stock, asked, numbers = moment
        after = moment.after
        facts += checkable(stock, asked, numbers) + checkable(old.name, old.facts, numbers)
        phrases.append(_month(moment))
        names += [stock, old.name]
    return problem(text, facts + after, names, phrases, _must_say(story), after, LONGEST)
