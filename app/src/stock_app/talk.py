""" "Why did I lose?": the AI reads the whole lost level, finds the real reason and explains it.

Python measures everything (review.py) and lists what can be the reason (reasons.py). The AI
explains one in its own simple words, and our code says how the level was lost. Then Python reads
its answer (review_check.py). If it is wrong, slow or busy, our own sentences come, from the same
facts.
"""

import re

from psycopg_pool import ConnectionPool

from stock_app.ai import Ai
from stock_app.ai_texts import Page
from stock_app.claims import sentences_of, tells_the_end, without_the_end
from stock_app.coach import text_of
from stock_app.position import Position
from stock_app.reasons import Cause, about_stocks, about_the_end, find_causes
from stock_app.review import Review, read_review
from stock_app.review_check import plain, problem, strange_words, without_empty
from stock_app.rules import Why, bots_to_beat
from stock_app.strict import Strict

RULES = """\
You are the friendly coach in a stock game for beginners. The player just lost a level and asks: \
"Why did I lose?"
You get true facts about the whole level, and a list of possible reasons with letters. Choose the \
ONE reason that explains the loss best. Start your answer with its letter and a colon.
Then explain it to the player in 2 or 3 short sentences. Use very simple English, like to a \
friend. Say what the player did, what happened then, and why that was bad for the money.

- Use only numbers from the facts, written exactly the same. Do not calculate. Do not count.
- Say the name of the stock before its number, with the verb of the facts: fell, rose, cost, made.
- Use the numbers of the reason that you choose. At most 3 numbers in all.
- Talk only about the past. No advice, no "should", nothing about what could happen.
- The page itself says after your text how the level was lost. So never write about the level, \
lives or the goal. Write about bots only if your reason does, and then with its exact words.
- Never call the loss big or a lot of the money. The numbers are enough.
- Only easy words that a child knows.
- Plain sentences, no lists.

A sample with a made-up stock:
C: On day 3 you put 88% of your money into Blue Kite. Then Blue Kite fell 7.2%, and that cost you \
$612.40. With so much money in one stock, one bad stock was enough to hurt you."""
SLOW = 3  # Seconds. After a slow answer nobody has to wait for a second one.
CHANGES = {
    "number": "A number is not in the facts, or it does not fit to its stock or its verb.",
    "day": "You name a day on which this did not happen. Leave out the day.",
    "bots": "You do not know what the bots did. Say only how many of them had more money.",
    "long": "Your answer is too long.",
    "form": "Start with the letter of the reason and a colon. Write only plain sentences.",
    "big": "Only a small part of the money was lost, so do not call it big or a lot.",
    "time": "You only know the first and the last price, not every day between.",
    "profit": "The player did make some money. Say only that it was not enough.",
    "end": "The page itself says how the level was lost. Leave out level, lives, goal and bots.",
    "advice": "Do not tell the player what to do, and do not praise a stock.",
    "empty words": "One of your sentences has no fact. Write only sentences with a fact.",
    "life": "Only the wrong answer took the last life.",
}
AGAIN = """\
Write the whole answer again, shorter and simpler. Start with the letter and a colon. Use only the \
facts, with the name of the stock before its number."""
ANSWER = re.compile(r"\W*([A-K])\W+(.+)", re.DOTALL)


class Coached(Strict):
    """`ai`: the text is from the AI. `steps` is for a coach that uses tools."""

    text: str
    ai: bool
    steps: list[str]
    tip: str | None = None


def told(review: Review) -> str:
    """All that the AI knows. Nothing in it is from after the level."""
    causes = find_causes(review)
    lines = ["Facts:"]
    lines += [f"- {line}" for line in about_stocks(review)]
    if review.held and review.why != "question":
        lines.append(f"- On average, {review.cash}% of the money was cash.")
    if len(review.missed) > 1:
        lines.append("- There were wrong answers to the Joker on more than one day.")
    lines += ["Possible reasons:"]
    lines += [f"{letter}: {cause.text}" for letter, cause in _letters(causes).items()]
    lines.append(f'The page itself says after your text: "{about_the_end(review)}"')
    return "\n".join(lines)


def _letters(causes: list[Cause]) -> dict[str, Cause]:
    """Always in the order of the alphabet, so the AI does not see which one we would choose."""
    return dict(zip("ABCDEFGHIJK", sorted(causes, key=lambda one: one.kind), strict=False))


def own_words(review: Review) -> str:
    """Without the AI: the strongest reason, and how the level was lost."""
    return f"{find_causes(review)[0].text} {about_the_end(review)}"


def read_answer(answer: str, review: Review) -> tuple[str, str, str | None]:
    """The text for the player, the kind of the reason, and what is wrong with it."""
    found = ANSWER.fullmatch(plain(answer))
    cause = _letters(find_causes(review)).get(found[1]) if found else None
    if cause is None:
        return plain(answer), "", "form"
    said = without_empty(without_the_end(found[2].strip(), cause), review)
    text, wrong = _with_our_end(said, review, cause)
    sentences = sentences_of(said)
    while wrong and len(sentences) > 2:  # Two good sentences are enough without a bad last one.
        sentences.pop()
        shorter, still_wrong = _with_our_end(" ".join(sentences), review, cause)
        if still_wrong is None:
            return shorter, cause.kind, None
    return text, cause.kind, wrong


def _with_our_end(said: str, review: Review, cause: Cause) -> tuple[str, str | None]:
    """The whole text for the player, and what is wrong with it."""
    text = f"{said} {about_the_end(review)}"
    return text, problem(text, review, cause) or ("end" if tells_the_end(said, cause) else None)


def write(ai: Ai, review: Review) -> tuple[str | None, str, str | None, float]:
    """The text, its reason, what is wrong with it, and the seconds.

    If our check finds a mistake, the AI hears which one and may try once more.
    """
    talk = [{"role": "system", "content": RULES}, {"role": "user", "content": told(review)}]
    reply = ai.ask(talk)
    if reply.message is None:
        return None, "", reply.why, reply.seconds
    first = text_of(reply.message)
    text, kind, wrong = read_answer(first, review)
    if wrong is None or reply.seconds > SLOW:
        return text, kind, wrong, reply.seconds
    talk += [
        {"role": "assistant", "content": first},
        {"role": "user", "content": what_to_change(first, wrong, review)},
    ]
    again = ai.ask(talk)
    seconds = reply.seconds + again.seconds
    if again.message is None:
        return text, kind, wrong, seconds
    return *read_answer(text_of(again.message), review), seconds


def what_to_change(answer: str, wrong: str, review: Review) -> str:
    """The AI gets no new facts here, only what our check did not like."""
    words = strange_words(answer, review) if wrong == "word" else []
    if wrong == "missing" and (found := ANSWER.fullmatch(plain(answer))):
        must_say = _letters(find_causes(review))[found[1]].must_say
        change = f"Your answer must have all of these: {', '.join(must_say)}."
        return f"{change} {AGAIN}"
    change = CHANGES.get(wrong, "One of your sentences does not fit to the facts.")
    if words:
        change = f"Do not use these words: {', '.join(words)}."
    return f"{change} {AGAIN}"


def explain_loss(
    pool: ConnectionPool, ai: Ai | None, player: str, now: Position, why: Why
) -> Coached:
    """One question to the AI for each lost try. Without an AI our own sentences come."""
    with pool.connection() as connection:
        review = read_review(connection, now, why, bots_to_beat(now.stage))
    if ai is None:
        return _own(review)
    # No connection is held while the AI thinks.
    page = Page(pool, player, now, now.day, "coach")
    if not page.claim():
        saved = page.saved()
        if saved is None or not _still_right(*saved, review):
            return _own(review)
        return Coached(text=saved[0], ai=True, steps=[])
    text, kind, wrong, seconds = write(ai, review)
    page.save(text, wrong, seconds, [kind] if kind else [])
    return _own(review) if wrong or text is None else Coached(text=text, ai=True, steps=[])


def _still_right(text: str, kinds: list[str], review: Review) -> bool:
    """The check may be stricter now than on the day when this text was written."""
    causes = [cause for cause in find_causes(review) if [cause.kind] == kinds]
    return bool(causes) and problem(text, review, causes[0]) is None


def _own(review: Review) -> Coached:
    return Coached(text=own_words(review), ai=False, steps=[])
