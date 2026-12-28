"""Sentences of the coach that say something without a number. They must be true too."""

import re

from stock_app.checked import DOWN, UP
from stock_app.market import START_CASH
from stock_app.review import Review

HALF, ALMOST_ALL = 51, 80  # Percent of the money
MOST = re.compile(r"\b(most|almost all|nearly all|mostly) (of )?(your|the) (\w+ )?money", re.I)
MANY = re.compile(r"\bmost of (your|the) (\w+ )?stocks", re.IGNORECASE)
NEVER = re.compile(
    r"\bnever bought|\b(did not|didn't) (buy|invest)(?! enough)|\bno stocks?\b", re.IGNORECASE
)
# Only a wrong answer can take the last life there, never an amount of money.
LIFE_FOR_MONEY = re.compile(r"(\$|\b(loss|cost|drop)\b).*\b(life|lives)\b", re.IGNORECASE)
MADE_A_STOCK = re.compile(r"\b(made|earned|gave) <\d+>|\bhad <\d+> (rose|fell)", re.IGNORECASE)
# A lost level costs about 5% of the money, never a big part of it.
BIG_PART = re.compile(
    r"\b(took|cost|lost|lose|loss)\b[^.]*"
    r"\b((big|large|huge|good) (part|share|piece)|lot|most|much) of (your|the) (\w+ )?money",
    re.IGNORECASE,
)
# After day 30 the level was finished, only not won.
NOT_FINISHED = re.compile(r"\b(not|never) (finish|complete)", re.IGNORECASE)
LAST = re.compile(r"\blast life\b|\bno lives\b", re.IGNORECASE)
BOTS = re.compile(r"\bbots?\b", re.IGNORECASE)
# Nothing says what the bots did, only how much money they had.
BOTS_DID = re.compile(
    r"\bbots? (?!and\b|so\b)(\w+ )?(fell|lost|dropped|invest\w*|bought|sold|held|traded|put)\b",
    re.IGNORECASE,
)
BOTS_CASH = re.compile(r"\bbots?\b[^.,]{0,20}\bcash\b", re.IGNORECASE)
# Not true if the player was ahead of one of them.
ALL_BOTS = re.compile(r"\b(the|all|every|each) (the )?bots? (\w+ )?(had|were|was)\b", re.IGNORECASE)
# Only "could not" is about the past. "You could" is advice.
COULD = re.compile(r"\bcould(?! not\b)", re.IGNORECASE)
LARGER = re.compile(r"\b(larger|bigger|greater) than|\boutweighed", re.IGNORECASE)
ANSWER = re.compile(r"\b(right|correct|answer was|answered|said|chose|wanted)\b", re.IGNORECASE)
RIGHT = re.compile(
    r"(?:(?:right|correct) (?:answer|stock|one) was|wanted|instead of) <(\d+)>"
    r"|<(\d+)> was (?:the )?(?:right|correct)"
)
GIVEN = re.compile(r"(?:said|chose|answered|(?:wrong|your) answer was) <(\d+)>")


def false_claim(text: str, sentences: list[str], names: list[str], review: Review) -> str | None:
    """One word for what is wrong. The names are written as their places in `names`."""
    if (match := MOST.search(text)) and not _is_most(match[0].lower(), review):
        return "most"
    if MANY.search(text) and 2 * len(review.losers) <= len(review.held):
        return "most"
    if NEVER.search(text) and review.held:
        return "never"
    if COULD.search(text):
        return "could"
    if (
        (BOTS.search(text) and review.why != "bots")
        or BOTS_DID.search(text)
        or BOTS_CASH.search(text)
        or (ALL_BOTS.search(text) and review.ahead_of > 0)
    ):
        return "bots"
    if LAST.search(text) and not review.last_life:
        return "life"
    if review.why == "question" and any(map(LIFE_FOR_MONEY.search, sentences)):
        return "life"
    if review.why == "bots" and NOT_FINISHED.search(text):
        return "finish"
    if any(map(BIG_PART.search, sentences)):
        return "big"
    if MADE_A_STOCK.search(text):
        return "grammar"
    if not all(_loss_was_larger(text[: match.start()], review) for match in LARGER.finditer(text)):
        return "larger"
    return None if all(_right_answer(one, names, review) for one in sentences) else "answer"


def _is_most(words: str, review: Review) -> bool:
    parts = [review.cash, *(one.most for one in review.held)]
    return max(parts) >= (ALMOST_ALL if "all" in words else HALF)


def _loss_was_larger(before: str, review: Review) -> bool:
    """Only "the loss was larger than the gain", if the player ended with less than at the start."""
    ways = [word for word in re.findall(r"[a-z]+", before.lower()) if _is_way(word)]
    return review.total < START_CASH and bool(ways) and bool(DOWN.fullmatch(ways[-1]))


def _is_way(word: str) -> bool:
    return bool(UP.fullmatch(word) or DOWN.fullmatch(word)) or word in ("profit", "profits")


def _right_answer(sentence: str, names: list[str], review: Review) -> bool:
    """Who said what to the Joker, and what was right."""
    if not re.search(r"<\d+>", sentence) or not ANSWER.search(sentence):
        return True
    right, given = RIGHT.search(sentence), GIVEN.search(sentence)
    if right is None and given is None:
        return False
    right_name = names[int(right[1] or right[2])] if right else None
    given_name = names[int(given[1])] if given else None
    return any(
        given_name in (None, one.given) and right_name in (None, one.right) for one in review.missed
    )
