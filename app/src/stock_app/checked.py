"""Reads a text of the AI like a strict teacher. One wrong word, and nobody sees the text.

Every number must be one of ours and belong to the name before it, with the right direction and the
right time. Other names, comparisons, advice and anything about the future are not allowed.
"""

import re
from collections.abc import Collection, Sequence
from typing import NamedTuple

LONGEST = 280
UP = re.compile(
    "rose|risen?|rises|rising|gain(s|ed|ing)?|climb(s|ed|ing)?|grew|grow(s|ing|n)?|increas(ed?|es|ing)"
    "|up|jump(s|ed|ing)?|won|wins?|made|soar(s|ed|ing)?|surg(ed?|es|ing)|rall(y|ied|ies)"
    "|recover(s|ed|y)?|bounc(ed?|es|ing)",
    re.IGNORECASE,
)
DOWN = re.compile(
    "fell|fall(s|en|ing)?|drop(s|ped|ping)?|lost|loss(es)?|los(e|es|ing)|decreas(ed?|es|ing)|down"
    "|declin(ed?|es|ing)|sank|sinks?|cost|plung(ed?|es|ing)|crash(ed|es|ing)?|slid(es?|ing)?"
    "|slip(s|ped|ping)?|tumbl(ed?|es|ing)|shrank",
    re.IGNORECASE,
)
TIMES = {"today": "day", "day": "day", "week": "week", "month": "month", "year": "year"}
FORBIDDEN = re.compile(
    "buy(ing)?|sell(ing)?|hold|invest|should|must|shall|will|would|recommend|predict|likely"
    "|probably|expect(ed)?|guarantee|always|never|again|tomorrow|future|safe|promise|avoid|advice"
    "|tip|more|less|higher|lower|bigger|smaller|better|worse|than|above|faster|slower|calmer"
    "|stronger|weaker|not|no|.*n't|half|doubled?|twice|tripled|percent|two|three|four|five|six"
    "|seven|eight|nine|ten|hundred|thousand|dozen",
    re.IGNORECASE,
)
# A sentence may begin with one of these words, or with one of our names.
FIRST = re.compile(
    "in|after|the|that|this|it|both|then|over|during|your|you|on|now|like|back|at|but|and|today"
    "|here|for|with|when|from|while|its|there|also|similarly|just|as|so",
    re.IGNORECASE,
)
TEN_DAYS = re.compile(r"\b(?:10|ten)(?: trading)? days\b", re.IGNORECASE)
TOKEN = re.compile(r"\$?\d[\d,]*(?:\.\d+)?%?|<\d+>|<T>|[A-Za-z]+(?:'[a-z]+)?|[.!?](?=\s|$)")


class Fact(NamedTuple):
    """`way` is 1 for up, -1 for down and 0 for neither. `time` is day, week, month, year, after."""

    owner: str
    number: str
    way: int
    time: str | None


def problem(
    text: str,
    facts: Sequence[Fact],
    names: Collection[str] = (),
    dates: Collection[str] = (),
    must_say: Collection[str] = (),
) -> str | None:
    """None if everything is right, or one word for what is wrong.

    `names` may be in the text without a number, and `dates` are allowed as they are.
    """
    text = _plain(text)
    if not text:
        return "empty"
    if len(text) > LONGEST:
        return "long"
    if re.search(r"[^A-Za-z0-9 .,%$'()!?:;&/+-]", text):
        return "form"
    if re.search(r"[+-]\s?\$?\d", text):
        return "sign"
    owners = sorted({fact.owner for fact in facts} | {*names}, key=len, reverse=True)
    for place, name in enumerate(owners):
        text = re.sub(rf"(?<![\w<]){re.escape(_plain(name))}(?!\w)", f"<{place}>", text)
    for one in dates:
        text = text.replace(one, "then")
    tokens = TOKEN.findall(TEN_DAYS.sub("<T>", text))
    return _words(tokens) or _numbers(tokens, facts, owners, must_say)


def _plain(text: str) -> str:
    """The same text with simple hyphens, spaces and quotes."""
    text = re.sub("[\u2010-\u2014\u2212]", "-", text)
    text = re.sub("[\u2018\u2019]", "'", text)
    return re.sub("[ \u00a0\u202f\u2009]+", " ", text).strip()


def _words(tokens: Sequence[str]) -> str | None:
    begins = True
    for token in tokens:
        if token[0].isalpha():
            if FORBIDDEN.fullmatch(token):
                return "word"
            if token[0].isupper() and not (begins and FIRST.fullmatch(token)):
                return "name"
        begins = token in {".", "!", "?"}
    return None


def _numbers(
    tokens: Sequence[str], facts: Sequence[Fact], owners: Sequence[str], must_say: Collection[str]
) -> str | None:
    owner, way, said, used = None, 0, set(), set()
    for place, token in enumerate(tokens):
        if token in {".", "!", "?"}:
            if way:
                return "direction"
        elif token[0] == "<" and token != "<T>":
            owner = owners[int(token[1:-1])]
        elif UP.fullmatch(token) or DOWN.fullmatch(token):
            if way:
                return "direction"
            way = 1 if UP.fullmatch(token) else -1
        elif token[0] in "$0123456789":
            when = _time(tokens, place, used)
            if not any(
                (fact.owner, fact.number, fact.way) == (owner, token, way)
                and when in (None, fact.time)
                for fact in facts
            ):
                return "number"
            said.add(token)
            way = 0
    if way:
        return "direction"
    return None if said.issuperset(must_say) else "missing"


def _time(tokens: Sequence[str], place: int, used: set[int]) -> str | None:
    """The time that belongs to a number: the next one after it, or else the last one before.

    `used` are the times that belong to an earlier number already.
    """
    for places in (range(place + 1, len(tokens)), range(place - 1, -1, -1)):
        for at in places:
            token = tokens[at]
            if at in used or token[0] in "$0123456789" or token in {".", "!", "?"}:
                break
            time = "after" if token == "<T>" else TIMES.get(token.lower())
            if time:
                used.add(at)
                return time
    return None
