"""Reads the answer of the coach before the player does. If anything is wrong, nobody sees it.

The coach uses its own words, but every number must be on the fact sheet, belong to the stock of
its sentence and go in the right direction. Every day must fit to what the player did then. Only
the words of simple_words.py are allowed, because a list of forbidden ones would always miss one.
"""

import re
from collections.abc import Iterator

from stock_app.checked import DOWN, UP, Fact
from stock_app.claims import false_claim, sentences_of
from stock_app.market import START_CASH
from stock_app.no_advice import is_advice, says_nothing
from stock_app.reasons import Cause, find_causes
from stock_app.review import Review
from stock_app.simple_words import KNOWN

LONGEST = 460
SENTENCES = 6
# A sum of money stands after one of these, and a win or a loss after its own verb.
PLACE = {"to", "with", "at", "was", "below", "under", "of", "had", "than", "from", "only", "about"}
SUM_ONLY = {"to", "below", "under", "with", "at"}
AND = {"and", ","}  # "It made you $5 from Blue Kite and $6 from Red Pine"
# Between a number and the stock after it, like "95% of your money into Blue Kite".
LINK = {*("into", "in", "on", "of", "from", "with", "your", "money", "the", "was", "went", "when")}
MORE_UP = {"earned", "earn", "increase", "gave", "giving"}
NO = {"not", "no", "didn't", "wasn't", "never", "without"}
BUY = {"bought", "buy", "buying", "added", "put", "invested"}
SELL = {"sold", "sell", "selling"}
CLAUSE = {",", "and", "so", "but", "while", "because"}  # A "not" ends here.
LOSE = {"lose", "losing", "lost", "loss"}
KEEP = {*("kept", "keep", "held", "hold", "holding", "until", "from", "by", "had", "owned", "over")}
# The AI writes "that fell cost you $5" now and then.
GRAMMAR = re.compile(r"\b(the|this|that) (fell|rose)\b|\b(fell|rose) (cost|made)\b", re.IGNORECASE)
# "On day 1 Blue Kite rose 5%": the numbers are never about only one day.
ON_ONE_DAY = re.compile(
    r"\bon <d\d+>,? (then )?(<\d+>|its price|it) (\w+ )?(rose|fell|dropped)", re.I
)
# Here "up" is no direction.
UP_WORDS = {"up to": "until", "catch up": "catch", "ended up": "ended", "end up": "end"}
UP_TO = re.compile(r"\b(up to|catch up|ended up|end up)\b", re.IGNORECASE)
TOKEN = re.compile(r"\$?\d+(?:,\d{3})*(?:\.\d+)?%?|<d\d+>|<\d+>|[A-Za-z]+(?:'[a-z]+)?|,")


def problem(text: str, review: Review, main: Cause) -> str | None:
    """None if everything is right, or one word for what is wrong."""
    text = plain(text)
    if not text:
        return "empty"
    if len(text) > LONGEST:
        return "long"
    if re.search(r"[^A-Za-z0-9 .,%$'()!:;&/-]", text) or re.search(r"[+-]\s?\$?\d", text):
        return "form"
    if any(plain(one).lower() not in text.lower() for one in main.must_say):
        return "missing"
    if GRAMMAR.search(text):
        return "grammar"
    names = all_names(review)
    text = _marked(text, names)
    if ON_ONE_DAY.search(text):
        return "day"
    sentences = _sentences(text)
    if len(sentences) > SENTENCES:
        return "long"
    return (
        false_claim(text, sentences, names, review)
        or _read(sentences, names, review)
        or ("advice" if any(map(is_advice, sentences)) else None)
        or ("empty words" if _empty(sentences, names, review) else None)
    )


def _marked(text: str, names: list[str]) -> str:
    """The names are written as their places in `names`, and "day 5" as <d5>."""
    for place, name in enumerate(names):
        text = re.sub(rf"(?<![\w<]){re.escape(plain(name))}(?!\w)", f"<{place}>", text)
    text = UP_TO.sub(lambda match: UP_WORDS[match[0].lower()], text)
    return re.sub(r"\bday (\d+)\b", r"<d\1>", text, flags=re.IGNORECASE)


def _sentences(text: str) -> list[str]:
    return [one for one in re.split(r"[.!:;](?=\s|$)", text) if one.strip()]


def _empty(sentences: list[str], names: list[str], review: Review) -> bool:
    """Is there a sentence without a fact? The ones of our own reasons are always true."""
    causes = " ".join(plain(cause.text) for cause in find_causes(review))
    ours = {one.strip().lower() for one in _sentences(_marked(causes, names))}
    return any(says_nothing(one, ours) for one in sentences)


def without_empty(text: str, review: Review) -> str:
    """The AI likes to close with a sentence that has no fact. The ones before it are enough."""
    names, kept = all_names(review), sentences_of(text)
    while len(kept) > 1 and _empty(_sentences(_marked(kept[-1], names)), names, review):
        kept.pop()
    return " ".join(kept)


def plain(text: str) -> str:
    """The same text with simple hyphens, spaces and quotes, and without stars for bold."""
    text = re.sub("[\u2010-\u2014\u2212]", "-", text).replace("**", "")
    text = re.sub("[\u2018\u2019]", "'", text)
    return re.sub("[ \u00a0\u202f\u2009]+", " ", text).strip()


def all_names(review: Review) -> list[str]:
    """The longest first. In the text a name is written as its place in this list."""
    names = {one.name for one in review.held} | review.bots.keys()
    for one in review.missed:
        names |= {one.given, one.right}
    names |= set(review.lesson.names) if review.lesson else set()
    return sorted(names, key=lambda name: (-len(name), name))


def _read(sentences: list[str], names: list[str], review: Review) -> str | None:
    owner = ""
    for sentence in sentences:
        tokens = TOKEN.findall(sentence)
        reader = Reader(tokens, names, review, owner)
        if wrong := _words(tokens) or reader.wrong():
            return wrong
        owner = reader.owner
    return None


def strange_words(text: str, review: Review) -> list[str]:
    """What the coach has to leave out when it tries again."""
    text = plain(text)
    for name in all_names(review):
        text = text.replace(plain(name), "")
    words = {token.lower() for token in TOKEN.findall(text) if token[0].isalpha()}
    return sorted(word for word in words if not (KNOWN.fullmatch(word) or _way(word)))


def _words(tokens: list[str]) -> str | None:
    for place, token in enumerate(tokens):
        if not token[0].isalpha():
            continue
        if not (KNOWN.fullmatch(token) or UP.fullmatch(token) or DOWN.fullmatch(token)):
            return "word"
        if token[0].isupper() and place and token not in ("Joker", "Joker's"):
            return "name"
    return None


class Reader:
    """Goes through one sentence. `owner` is the last stock that was named, so "it" means this."""

    def __init__(self, tokens: list[str], names: list[str], review: Review, owner: str) -> None:
        self.tokens, self.names, self.review, self.owner = tokens, names, review, owner
        self.words = [token.lower() for token in tokens]
        self.you = "you" if {"you", "your", "cash"} & {*self.words} else None
        self.facts = review.facts

    def wrong(self) -> str | None:
        way, last, at, said_no = 0, 0, 0, False
        for place, word in enumerate(self.words):
            if word.startswith("<d"):
                if not self._right_day(place):
                    return "day"
            elif word[0] == "<":
                self.owner = self._name(word)
            elif word in CLAUSE:
                said_no = False
            elif word in NO:
                said_no = True
            elif turn := _way(word):
                if said_no and not (turn > 0 and self._did_not_grow()):
                    return "not"
                way, at, said_no = (0 if said_no else turn), place, False
            elif word[0] in "$0123456789":
                before = self.words[place - 1] if place else ""
                if not self._right_number(place, before, way or (last if before in AND else 0)):
                    return "number"
                way, last = 0, way or last
        return None if way == 0 or self._true_without_number(way, at) else "way"

    def _name(self, word: str) -> str:
        return self.names[int(word[1:-1])]

    def _next_names(self, place: int) -> Iterator[tuple[str, list[str]]]:
        """The stocks after this place, and the words between."""
        for at in range(place + 1, len(self.words)):
            word = self.words[at]
            if word[0] == "<" and not word.startswith("<d"):
                yield self._name(word), self.words[place + 1 : at]

    def _right_number(self, place: int, before: str, way: int) -> bool:
        name, between = next(self._next_names(place), ("", []))
        owners = {self.owner, self.you, name if LINK.issuperset(between) else None}
        number = self.words[place].removesuffix(".00")
        return any(
            fact.number.removesuffix(".00") == number
            and fact.owner in owners
            and self._fits(fact, way, before)
            for fact in self.facts
        )

    def _fits(self, fact: Fact, way: int, before: str) -> bool:
        if fact.time and fact.time not in self.words:  # It needs its "week", "month" or "year".
            return False
        if fact.way:
            return fact.way == way and before not in SUM_ONLY
        return way == 0 or before in PLACE | AND

    def _did_not_grow(self) -> bool:
        """Cash never grows. For the player and for a stock it must be true."""
        if "cash" in self.words or ("enough" in self.words and self.review.why == "bots"):
            return True
        if self.you and self.review.total <= START_CASH:
            return True
        return any(one.name == self.owner and one.moved <= 0 for one in self.review.held)

    def _true_without_number(self, way: int, at: int) -> bool:
        """For example "it fell", or "that loss put you behind the bots"."""
        after = self.words[at + 1 : at + 4]
        if {"life", "lives", "level"} & {*self.words} or after[:1] in (["behind"], ["short"]):
            return True
        if self.words[at] in LOSE and "money" not in after:  # The player did lose the level.
            return True
        if {"bot", "bots"} & {*self.words}:
            best = max(self.review.bots.values())
            return best > START_CASH if way > 0 else bool(self.review.losers)
        return any(fact.way == way and fact.owner in (self.owner, self.you) for fact in self.facts)

    def _right_day(self, place: int) -> bool:
        """Did it happen on this day? "Bought" and "sold" need a trade of this stock."""
        day = int(self.words[place][2:-1])
        names = {self.owner, next(self._next_names(place), ("", []))[0]}
        held = [one for one in self.review.held if one.name in names]
        for word in [*reversed(self.words[:place]), *self.words[place + 1 :]]:
            if word in BUY:
                return any(day in one.buys for one in held)
            if word in SELL:
                return any(day in one.sells for one in held)
            if word in KEEP:
                break
        known = {1, self.review.day, *(one.day for one in self.review.missed)}
        return day in known or any(day in (*one.buys, *one.sells, one.until) for one in held)


def _way(word: str) -> int:
    if UP.fullmatch(word) or word in MORE_UP:
        return 1
    return -1 if DOWN.fullmatch(word) or word == "took" else 0
