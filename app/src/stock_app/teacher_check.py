"""Reads the words that the AI writes between our true pieces. If anything is wrong, nobody sees it.

The pieces come from our own code, so they are always right. What can be wrong: a piece behind the
wrong stock, or an extra word that the facts do not have.
"""

import re
from collections.abc import Iterator
from typing import NamedTuple

from stock_app.checked import DOWN, UP
from stock_app.review_check import plain
from stock_app.teacher_fine import wrong_words
from stock_app.teacher_words import AFTER, BEST, COMPARE, COMPARING, KIND, KNOWN, TIME
from stock_app.why_parts import WhyWrong

TOKEN = re.compile(
    r"\{\w+\}|<[ABC]>|[A-Za-z]+(?:'[a-z]+)?|\$?\d[\d.,]*%|\$?\d+(?:[.,]\d+)*|[,.!?;:]"
)
ENDS = {".", "!", "?", ";", ":"}
# Between a stock and its piece: "Ford {A1}, but then it also {A2}".
LINKS = {"and", "but", "then", "also", "still", "even", ",", "so", "only", "just"}
IT = {"it", "which", "that"}
# So many words besides the names and the pieces. With fewer it is only a list of numbers.
ENOUGH = 5
# A stock that rose in a week had a good week.
SAME = {"up": "good", "down": "bad", "good": "up", "bad": "down"}
NOT = {"not", "no", "never", "didn't", "doesn't", "isn't", "wasn't", "don't", "neither", "without"}
MOST = re.compile(r"most|best|\w{3,}est", re.IGNORECASE)
NO_MOST = {"lowest", "highest", "almost", "latest", "interest", "honest"}


class Said(NamedTuple):
    """`way`: up, down, good or bad. `time` is None if the words around it name no time."""

    stock: str
    way: str
    time: str | None


class Compared(NamedTuple):
    stock: str
    said_no: bool
    word: str
    price: bool


def problem(text: str, why: WhyWrong) -> str | None:
    """Of a text whose keys are all known: None, or one word for what is wrong."""
    owners = {"A": why.right, "B": why.given}
    pieces = [f"{owners[one.key[0]]} {one.text}." for one in why.facts]
    facts = _marked(" ".join([*why.because, why.text, *pieces]), why)
    known = {*_said(facts)}
    known |= {one._replace(way=SAME[one.way]) for one in known if one.way in SAME and one.time}
    compared = {one for tokens in _sentences(facts) for one in _compared(tokens)}
    asked = _asked(why)
    marked = _marked(text, why)
    for tokens in _sentences(marked):
        if wrong := _strange(tokens, asked) or _compares(tokens, why, compared):
            return wrong
    if not _in_place(marked):
        return "place"
    for one in _said(marked):
        if one not in known and not _without_time(one, known):
            return "way"
    own = {" ".join(one).lower() for one in _sentences([*facts, ".", *_marked(why.own, why)])}
    for one in _sentences(marked):
        checked = any(_said(one)) or any(_compared(one))
        if wrong := wrong_words(" ".join(one), checked, own):
            return wrong
    return None


def is_thin(text: str, why: WhyWrong) -> bool:
    """True, but only a list of numbers. The AI may try once more to say what they mean."""
    words = [token.lower() for token in _marked(text, why) if token[0].isalpha()]
    return len([word for word in words if word not in LINKS | IT]) < ENOUGH


def strange_words(text: str, why: WhyWrong) -> list[str]:
    """What the AI has to leave out when it tries again."""
    asked = _asked(why)
    words = {token.lower() for token in _marked(text, why) if token[0].isalpha()}
    return sorted(word for word in words if not _is_known(word, asked))


def _marked(text: str, why: WhyWrong) -> list[str]:
    """The stocks as <A> and <B>, and every other company of the game as <C>."""
    text = KIND.sub("try", plain(text)).replace("the most profit", "the most money")
    names = [(why.right, "A"), (why.given, "B"), *((one, "C") for one in why.others)]
    for name, mark in sorted(names, key=lambda one: -len(one[0])):
        text = re.sub(rf"(?<![\w<]){re.escape(plain(name))}(?!\w)", f"<{mark}>", text)
    return TOKEN.findall(re.sub(r"(<[ABC]>)'s\b", r"\1", text))


def _words(tokens: list[str]) -> set[str]:
    return {token.lower() for token in tokens if token[0].isalpha()}


def _asked(why: WhyWrong) -> set[str]:
    """The words of the question and of our own sentences."""
    words = _words(_marked(f"{why.question} {' '.join(why.because)} {why.own}", why))
    if BEST.search(why.question):
        words |= {"best", "made", "money"}  # With $1,000 in each stock it is the same one.
    if "would" in words:  # "The loss would be bigger"
        words.add("be")
    return words


def _sentences(tokens: list[str]) -> Iterator[list[str]]:
    sentence = []
    for token in tokens:
        if token in ENDS:
            yield sentence
            sentence = []
        else:
            sentence.append(token)
    yield sentence


def _is_known(word: str, asked: set[str]) -> bool:
    known = KNOWN.fullmatch(word) or word in asked or word in COMPARING or word == "biggest"
    return bool(known or UP.fullmatch(word) or DOWN.fullmatch(word))


def _strange(tokens: list[str], asked: set[str]) -> str | None:
    for place, token in enumerate(tokens):
        if token[0].isalpha():
            if not _is_known(token.lower(), asked):
                return "word"
            if place and token[0].isupper() and token != "I":
                return "name"
    return None


def _compares(tokens: list[str], why: WhyWrong, facts: set[Compared]) -> str | None:
    sides = next((sides for word, sides in COMPARE.items() if word in why.question.lower()), None)
    for one in _compared(tokens):
        if one in facts:
            continue
        if MOST.fullmatch(one.word):
            if one.stock == ("A" if one.said_no else "B"):
                return "most"
        elif (
            sides is None
            or one.price
            or not one.stock
            or one.word not in sides[(one.stock == "B") != one.said_no]
        ):
            return "more"
    return None


def _compared(tokens: list[str]) -> Iterator[Compared]:
    """Every word like "more" and "most", with its stock. `price`: a stock "costs more"."""
    stock, said_no, before = "", False, ""
    for place, token in enumerate(tokens):
        word = token.lower()
        if token in ("<A>", "<B>"):
            stock, said_no = token[1], False
        elif word in NOT:
            said_no = True
        elif word in COMPARING or (MOST.fullmatch(word) and word not in NO_MOST):
            after = tokens[place + 1 : place + 3]  # "The loss would be bigger with Ford"
            named = (
                after[1][1] if after[:1] == ["with"] and after[1:] in (["<A>"], ["<B>"]) else stock
            )
            yield Compared(named, said_no, word, before in ("cost", "costs"))
        if word not in ("a", "lot", "much"):
            before = word


def _in_place(tokens: list[str]) -> bool:
    stock = ""
    for place, token in enumerate(tokens):
        if token in ("<A>", "<B>"):
            stock = token[1]
        elif token[0] == "{":
            before = place - 1
            while before >= 0 and tokens[before].lower() in LINKS:
                before -= 1
            start = tokens[before].lower() if before >= 0 else ""
            if token[1] != stock or not (start in IT or start[:1] in ("<", "{")):
                return False
            if place + 1 < len(tokens) and tokens[place + 1].lower() in AFTER:
                return False
    return True


def _said(tokens: list[str]) -> Iterator[Said]:
    """Every word for up, down, good and bad, with its stock and its time."""
    for sentence in _sentences(tokens):
        stocks, said_no = [], False
        for place, token in enumerate(sentence):
            word = token.lower()
            if token in ("<A>", "<B>"):
                stocks, said_no = [token[1]], False
            elif word == "both":
                stocks = ["A", "B"]
            elif word in NOT:
                said_no = True
            elif word in (",", "and", "but", "while"):
                said_no = False
            elif way := _way(word):
                for stock in stocks:
                    yield Said(stock, f"not {way}" if said_no else way, _time(sentence, place))


def _way(word: str) -> str | None:
    if word in ("good", "bad"):
        return word
    if word in ("made", "cost", "costs", "up", "down", "lose", "win"):
        return None
    return "up" if UP.fullmatch(word) else "down" if DOWN.fullmatch(word) else None


def _time(sentence: list[str], place: int) -> str | None:
    """The first time word after it, before the next stock or word for up and down.

    "The month of Nike was bad": for good and bad the time may stand before it.
    """
    for token in sentence[place + 1 :]:
        word = token.lower()
        if word in TIME:
            return TIME[word]
        if token[0] in "<{," or _way(word):
            break
    if _way(sentence[place].lower()) not in ("good", "bad"):
        return None
    for token in reversed(sentence[:place]):
        if token.lower() in TIME:
            return TIME[token.lower()]
        if token[0] in "<{,":
            return None
    return None


def _without_time(one: Said, known: set[Said]) -> bool:
    """ "It rose" is true if it rose at any time. "It did not rise" only if it never did."""
    if one.way.startswith("not "):
        way = one.way.removeprefix("not ")
        return not any(
            (fact.stock, fact.way) == (one.stock, way) and one.time in (None, fact.time)
            for fact in known
        )
    return (
        one.time is None
        and one.way in ("up", "down")
        and any((fact.stock, fact.way) == (one.stock, one.way) for fact in known)
    )
