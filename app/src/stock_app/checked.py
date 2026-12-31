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
    "|declin(ed?|es|ing)|sank|sinks?|cost(s|ing)?|plung(ed?|es|ing)|crash(ed|es|ing)?|slid(es?|ing)?"
    "|slip(s|ped|ping)?|tumbl(ed?|es|ing)|shrank",
    re.IGNORECASE,
)
TIMES = {"today": "day", "day": "day", "week": "week", "month": "month", "year": "year"}
# A sentence may begin with one of these words, or with one of our names.
FIRST = re.compile(
    "in|after|the|that|this|it|both|then|over|during|your|you|on|now|like|back|at|but|and|today"
    "|here|for|with|when|from|while|its|there|also|similarly|just|as|so|of",
    re.IGNORECASE,
)
# Besides the words above and the ones for up and down, only these. Everything else is refused: a
# list of forbidden words would always miss one, like "a sure winner".
KNOWN = re.compile(
    "an?|almost|answer|are|around|because|before|below|bots?|bought|business|by|chose|company"
    "|days?|did|does|each|earlier|example|first|had|has|highest|is|kind|looks?|looked|lot|lowest"
    "|money|months?|most|moved?|moves|moving|much|normal|old|or|past|picked|prices?|s|said|same"
    "|similar|stocks?|times?|traded|trading|usual|usually|was|weeks?|were|which|years?",
    re.IGNORECASE,
)
# "Right" and "moment" are words of advice too, so they are only allowed here. <1> is a name.
FIXED = re.compile(
    r"\b(the )?(right|correct) (answer|stock) was <\d+>|\b(a|the|this) similar moment was <\d+>",
    re.IGNORECASE,
)
# Good words can still make advice, like "your money is in Ford". So every sentence has a number
# that was checked, or it is one of these. "Then" is one of the phrases.
NO_NUMBER = re.compile(
    r"you (said|chose|picked) <\d+>( but)?|the old example is <\d+> in then|in then"
    r"|<\d+> looked similar in then|you bought (it|<\d+>) (first )?(on )?then"
    r"|(of your stocks )?you had the most money in <\d+>"
    r"|<\d+> and <\d+> are in the same business"
    r"|<\d+> was almost at its lowest price of a year|then",
    re.IGNORECASE,
)
TEN_DAYS = re.compile(r"\b(?:next )?(?:10|ten)(?: trading)? days\b", re.IGNORECASE)
# What came after the old example must not be told as what came before it.
BEFORE = re.compile(
    r"\b(last|past|previous|first|before|earlier)( the| those| these)? (10|ten)( trading)? days\b"
    r"|\b(10|ten)( trading)? days (before|earlier|ago|until|up to|to)\b",
    re.IGNORECASE,
)
ENDS = {".", "!", "?", ";"}
TOKEN = re.compile(r"\$?\d[\d,]*(?:\.\d+)?%?|<\d+>|<T>|[A-Za-z]+(?:'[a-z]+)?|[.!?;](?=\s|$)")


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
    phrases: Collection[str] = (),
    must_say: Collection[str] = (),
    must_tell: Collection[Fact] = (),
    longest: int = LONGEST,
) -> str | None:
    """None if everything is right, or one word for what is wrong.

    `names` may be in the text without a number, and `phrases` are allowed as they are. All of
    `must_say` has to be there, and every fact of `must_tell` together with its time.
    """
    text = _plain(text)
    if not text:
        return "empty"
    if len(text) > longest:
        return "long"
    if re.search(r"[^A-Za-z0-9 .,%$'()!?:;&/+-]", text):
        return "form"
    if re.search(r"[+-]\s?\$?\d", text):
        return "sign"
    if BEFORE.search(text):
        return "time"
    missing = any(_plain(one) not in text for one in must_say)
    owners = sorted({fact.owner for fact in facts} | {*names}, key=len, reverse=True)
    for place, name in enumerate(owners):
        text = re.sub(rf"(?<![\w<]){re.escape(_plain(name))}(?!\w)", f"<{place}>", text)
    for one in phrases:
        text = re.sub(rf"\b{re.escape(_plain(one))}(?!\w)", "then", text, flags=re.IGNORECASE)
    tokens = TOKEN.findall(TEN_DAYS.sub("<T>", text))
    return (
        _words(tokens)
        or _numbers(tokens, facts, owners, must_tell)
        or ("missing" if missing else None)
        or ("empty words" if any(map(_says_nothing, _sentences(tokens))) else None)
    )


def _plain(text: str) -> str:
    """The same text with simple hyphens, spaces and quotes."""
    text = re.sub("[\u2010-\u2014\u2212]", "-", text)
    text = re.sub("[\u2018\u2019]", "'", text)
    return re.sub("[ \u00a0\u202f\u2009]+", " ", text).strip()


def _words(tokens: Sequence[str]) -> str | None:
    begins = True
    for token in TOKEN.findall(FIXED.sub("the answer", " ".join(tokens))):
        if token[0].isalpha():
            if token[0].isupper() and not (begins and FIRST.fullmatch(token)):
                return "word" if FIRST.fullmatch(token) else "name"
            if not any(words.fullmatch(token) for words in (FIRST, KNOWN, UP, DOWN)):
                return "word"
        begins = token in ENDS
    return None


def _sentences(tokens: Sequence[str]) -> list[str]:
    """Without the fixed words, which are always allowed."""
    return re.split(r" ?[.!?;] ?", FIXED.sub("", " ".join(tokens)))


def _says_nothing(sentence: str) -> bool:
    """No number, and none of the sentences that need no number."""
    words = sentence.strip()
    return bool(words) and not re.search(r"(?<!<)\b\d", words) and not NO_NUMBER.fullmatch(words)


def _numbers(
    tokens: Sequence[str], facts: Sequence[Fact], owners: Sequence[str], must_tell: Collection[Fact]
) -> str | None:
    owner, way, used, told = "", 0, set(), set()
    for place, token in enumerate(tokens):
        if token in ENDS:
            if way:
                return "direction"
        elif token[0] == "<" and token != "<T>":
            if way:  # "Lost" or "rose" must come after the name that it is about.
                return "direction"
            owner = owners[int(token[1:-1])]
        elif UP.fullmatch(token) or DOWN.fullmatch(token):
            if way:
                return "direction"
            way = 1 if UP.fullmatch(token) else -1
        elif token[0] in "$0123456789":
            fits = [fact for fact in facts if fact[:3] == (owner, token, way)]
            fact = _at_its_time(fits, _times(tokens, place, used), used)
            if fact is None:
                return "number"
            told.add(fact)
            way = 0
    if way:
        return "direction"
    return None if told.issuperset(must_tell) else "missing"


def _at_its_time(facts: Sequence[Fact], times: dict[str, int], used: set[int]) -> Fact | None:
    """The fact that the sentence tells. A time word belongs to only one number."""
    for time, place in times.items():
        for fact in facts:
            if fact.time == time:
                used.add(place)
                return fact
    timeless = [fact for fact in facts if fact.time is None]
    if timeless:
        return timeless[0]
    # Without any time word the sentence is not wrong, but it does not tell what came after.
    others = [fact for fact in facts if fact.time != "after"]
    return others[0] if others and not times else None


def _times(tokens: Sequence[str], place: int, used: set[int]) -> dict[str, int]:
    """The next time word after a number, and the last one before it, with their places."""
    found: dict[str, int] = {}
    for places in (range(place + 1, len(tokens)), range(place - 1, -1, -1)):
        for at in places:
            token = tokens[at]
            if at in used or token[0] in "$0123456789" or token in ENDS:
                break
            if time := "after" if token == "<T>" else TIMES.get(token.lower()):
                found.setdefault(time, at)
                break
    return found
