"""The AI explains a wrong answer to the Joker, like a good teacher.

It gets the question, the reason, and true pieces of sentences without their numbers. Where a piece
belongs it writes its key, like {A1}, and our code writes the whole piece in. If its text is not
right, our own sentences come, with the same reason.
"""

import re

from stock_app.ai import Ai
from stock_app.coach import text_of
from stock_app.review_check import plain
from stock_app.teacher_check import is_thin, problem, strange_words
from stock_app.why_parts import KEY, WhyWrong, fill

LONGEST = 400
SLOW = 3  # Seconds. After a slow answer nobody has to wait for a second one.
# The only digits that the AI may write: the ones that the question itself has.
ASKED = re.compile(r"\$1,000|\b(1 (week|month|year)|3 months|12 months|5 days|10%)(?!\w)")
RULES = """\
You are the Joker, the friendly coach in a stock game for beginners. The player gave a wrong \
answer to your question and asks: "Why did I lose?"
Talk like a good teacher to a friend: warm, natural, very simple English, 2 to 4 short sentences:
1. what was understandable about the answer, or a few kind words;
2. why the stock of the player does not fit;
3. why the right stock does, in the words of the question.

You get true pieces of sentences with a key, like {A1} = fell #% in the last month. Write the key \
with its braces where this piece belongs, right after the name of its stock or after "it". The \
page puts the whole piece there, with the real number. So never write the words of a piece again, \
and never write a number yourself. Read your sentence with the piece in it: it must be good English.
Bad: Old Mill had a {B1}. Bad: Old Mill rose on {B1}. Good: Old Mill {B1}. Good: Old Mill was a \
good guess, but it {B1}.
- Keys with A belong to the right stock, keys with B to the stock of the player.
- Use every key that is marked "needed", each one once.
- Say only what the facts say. No reasons why a price moved, no advice, nothing about the future.
- Do not write about lives, levels or the end of the game.
- Do not start with "You lost because". Never write "the data", "the facts" or "correct choice".

Samples with other, made-up stocks:
Question: Which stock is the calmest? The player said Gray Owl, right is Red Barn.
{A1} = moved #% on a normal day (needed). {B1} = moved #% on a normal day (needed)
Good: Gray Owl looks calm, but it {B1}. Red Barn {A1}, and no other stock was calmer. That is why \
it was Red Barn.
Question: Which stock rose this month but fell today? The player said Old Mill, right is Snow Fox.
{A2} = fell #% today (needed). {B2} = rose #% today (needed)
Good: So close! Old Mill had a good month too, but then it also {B2}. Snow Fox is the one that \
turned around: after a good month it {A2}.
Question: Of the stocks that fell today, which one is the closest to its yearly high? The player \
said Blue Kite, right is Tall Pine.
{A1} = fell #% today (needed). {B1} = rose #% today (needed)
Good: This one was tricky, because the question has two parts. Blue Kite {B1}, so it was already \
out after the first part. Tall Pine {A1}, so it was still in."""
CHANGES = {
    "digit": "You wrote a number. Write only the key of its piece, like {A1}.",
    "key": "You used a key that is not in the list, or without its braces.",
    "long": "Your answer is too long.",
    "form": "Write only plain sentences.",
    "thin": "You only named the pieces. Say also what they mean for the question, like a teacher.",
    "twice": "You used a key twice.",
    "place": 'A key must stand right after its stock or after "it". The piece has its verb and'
    " its time already, so do not write them again.",
    "way": "You said that a stock went up or down, or was good or bad. The facts do not say it.",
    "most": "Only the right stock was the most.",
    "more": "Do not compare with words like more or less. The numbers show it.",
    "advice": "Do not tell the player what to do. Say only why the answer was wrong.",
    "right": "The answer of the player was wrong. Never say that it was right or fits.",
    "empty words": "One of your sentences says nothing. Write only sentences with a piece in them.",
    "name": "Name only the two stocks.",
}
AGAIN = "Write the whole answer again, short, simple and friendly, only with the facts."


def told(why: WhyWrong) -> str:
    """All that the AI knows. There is no price and no percent in it."""
    lines = [
        f"Question: {why.question}",
        f"The player said: {why.given}",
        f"Right answer: {why.right}",
        "Why:",
        *(f"- {one}" for one in why.because),
        "Pieces:",
    ]
    lines += [
        f"- {{{one.key}}} = {one.without_numbers}{' (needed)' if one.must else ''}"
        for one in why.facts
    ]
    return "\n".join(lines)


def clean(answer: str, why: WhyWrong) -> str:
    """Plain quotes, and no words right before a key that its piece begins with."""
    text = re.sub("[\u201c\u201d]", '"', plain(answer))
    for one in why.facts:
        words = one.form.partition("{")[0].split()
        for count in range(len(words), 0, -1):
            twice = rf"\b{re.escape(' '.join(words[:count]))} (?=\{{{one.key}\}})"
            text, found = re.subn(twice, "", text)
            if found:
                break
    return text


def read(answer: str, why: WhyWrong) -> tuple[str, str | None]:
    """The text for the player, and one word for what is wrong with it."""
    text = clean(answer, why)
    wrong = _problem(text, why)
    return (text if wrong else fill(text, why.facts)), wrong


def _problem(text: str, why: WhyWrong) -> str | None:
    if not text:
        return "empty"
    if len(text) > LONGEST:
        return "long"
    keys = KEY.findall(text)
    rest = KEY.sub("", text)
    if not {*keys} <= {one.key for one in why.facts} or re.search(r"[{}]|\b[AB]\d\b", rest):
        return "key"
    if re.search(r"\d", ASKED.sub("", rest)):
        return "digit"
    if re.search(r"[^A-Za-z0-9 .,%$'\"()!?:;&/-]", rest):
        return "form"
    if len(keys) != len({*keys}):
        return "twice"
    return "missing" if missing(text, why) else problem(text, why)


def missing(text: str, why: WhyWrong) -> list[str]:
    """What the reason needs: both stocks, and the numbers that decide."""
    keys = {*KEY.findall(text)}
    names = [name for name in (why.given, why.right) if plain(name) not in text]
    return names + [f"{{{one.key}}}" for one in why.facts if one.must and one.key not in keys]


def teach(ai: Ai, why: WhyWrong) -> tuple[str | None, str | None, float]:
    """The text with its keys, what is wrong with it, and the seconds."""
    talk = [{"role": "system", "content": RULES}, {"role": "user", "content": told(why)}]
    reply = ai.ask(talk)
    if reply.message is None:
        return None, reply.why, reply.seconds
    first = clean(text_of(reply.message), why)
    wrong = _problem(first, why)
    change = wrong or ("thin" if is_thin(first, why) else None)
    if change is None or reply.seconds > SLOW:
        return first, wrong, reply.seconds
    talk += [
        {"role": "assistant", "content": first},
        {"role": "user", "content": what_to_change(first, change, why)},
    ]
    again = ai.ask(talk)
    seconds = reply.seconds + again.seconds
    second = clean(text_of(again.message), why) if again.message else ""
    still_wrong = _problem(second, why)
    if again.message is None or (still_wrong and wrong is None):
        return first, wrong, seconds
    return second, still_wrong, seconds


def what_to_change(text: str, wrong: str, why: WhyWrong) -> str:
    if wrong == "missing":
        return f"Your answer must have all of these: {', '.join(missing(text, why))}. {AGAIN}"
    if wrong == "word":
        return f"Do not use these words: {', '.join(strange_words(text, why))}. {AGAIN}"
    return f"{CHANGES.get(wrong, 'One of your sentences does not fit to the facts.')} {AGAIN}"
