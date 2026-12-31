"""The words of a question say exactly what the code checks."""

import re
from fractions import Fraction

import pytest
from test_teacher_check import why_of

from stock_app.cards import WORDS, Card, load, save
from stock_app.patterns import ALMOST
from stock_app.teacher import read


def words_of(kind: str) -> str:
    return WORDS[kind].question.replace("**", "")


def test_percent_return_asks_about_the_percent() -> None:
    """With whole shares, the stock with the most percent does not always make the most money."""
    assert "grew the most in percent" in words_of("percent return")
    assert "money" not in words_of("percent return")


def test_diversification_asks_what_we_know() -> None:
    """We know the industry. Nobody knows which stock the news will hit."""
    assert words_of("diversification").endswith("Which other stock here is in the same industry?")
    assert "likely" not in words_of("diversification")


def test_almost_has_its_limit() -> None:
    """The hint is right even if somebody changes the limit in the code."""
    found = re.search(r"at most (\d+)% above", WORDS["52-week low"].hint)
    assert found
    assert 1 + Fraction(int(found[1]), 100) == ALMOST


@pytest.mark.parametrize("asks", ["made you the most money", "grew the most in percent"])
def test_the_teacher_knows_the_old_and_the_new_question(asks: str) -> None:
    """A saved card keeps its words, so both are still in the game."""
    why = why_of("percent return")._replace(question=f"You put $1,000 in each. Which one {asks}?")
    assert read(f"{why.own} So Ford was the best.", why)[1] is None
    assert read(f"{why.own} So Nike was the best.", why)[1] == "most"


def test_a_saved_question_keeps_its_old_words() -> None:
    old = WORDS["percent return"]._replace(question="Which one **made you the most money**?")
    card = Card("percent return", old, {"A": (1, 2, 3)}, "A")
    assert load("percent return", "A", save(card)).words == old
