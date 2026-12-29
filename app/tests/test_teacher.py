"""The AI explains a wrong answer to the Joker. It writes keys, and our code writes the numbers."""

import re

import pytest
from test_after import NAMES
from test_why_wrong import card

from stock_app.ai import Message, Reply
from stock_app.cards import WORDS, Kind
from stock_app.teacher import LONGEST, clean, read, teach, told
from stock_app.why_card import why_card
from stock_app.why_parts import WhyWrong

GOOD = (
    "Nice try! Nike had a bad month too, but then it also {B2}. Ford {A1}, but after that it {A2}."
)
SHOWN = (
    "Nice try! Nike had a bad month too, but then it also fell 1.0% in the last week. Ford fell"
    " 8.0% in the last month, but after that it rose 3.0% in the last week."
)


class MadeUpAi:
    """Gives these answers, one after the other. None: it is busy."""

    def __init__(self, *answers: str | None, seconds: float = 1) -> None:
        self.answers, self.seconds, self.asked = list(answers), seconds, []

    def ask(self, messages: list[Message], tools: list[Message] | None = None) -> Reply:
        self.asked.append([*messages])
        text = self.answers.pop(0)
        if text is None:
            return Reply(None, "busy", 0)
        return Reply({"role": "assistant", "content": text}, None, self.seconds)


@pytest.fixture
def why() -> WhyWrong:
    return why_card(card("bounce"), "B", NAMES)


def test_our_code_writes_the_numbers(why: WhyWrong) -> None:
    assert read(GOOD, why) == (SHOWN, None)


@pytest.mark.parametrize(
    ("old", "new", "wrong"),
    [
        ("{A2}", "3.0%", "digit"),
        ("{A2}", "{A7}", "key"),
        ("{A2}", "{A2", "key"),
        ("{A2}", "A2", "key"),
        ("it {A2}", "it rose", "missing"),
        ("also {B2}", "also fell", "missing"),
        ("Nike", "It", "missing"),
        ("Nice try!", "Nice try! " * 40, "long"),
        ("Nice try!", "<b>Nice</b> try!", "form"),
        (GOOD, "", "empty"),
    ],
)
def test_a_text_that_nobody_sees(why: WhyWrong, old: str, new: str, wrong: str) -> None:
    assert read(GOOD.replace(old, new), why)[1] == wrong


@pytest.mark.parametrize("kind", WORDS)
def test_our_own_sentences_pass(kind: Kind) -> None:
    """So the check is not too strict. The AI may write times like "1 week ago" too."""
    why = why_card(card(kind), "B", NAMES)
    assert read(why.own, why) == (why.text, None)


@pytest.mark.parametrize("kind", WORDS)
def test_the_ai_gets_the_question_and_no_number(kind: Kind) -> None:
    why = why_card(card(kind), "B", NAMES)
    asked = told(why)
    assert why.question in asked
    assert all(one in asked for one in why.because)
    assert all(f"{{{one.key}}}" in asked and one.without_numbers in asked for one in why.facts)
    values = [value for one in why.facts for value in one.values]
    assert not any(value in asked for value in values if re.search(r"[.$%]", value))


def test_a_good_answer_is_asked_once(why: WhyWrong) -> None:
    ai = MadeUpAi(GOOD)
    assert teach(ai, why) == (GOOD, None, 1)
    assert len(ai.asked) == 1


def test_it_hears_its_mistake_and_tries_once_more(why: WhyWrong) -> None:
    ai = MadeUpAi(GOOD.replace("it {A2}", "it rose"), GOOD)
    assert teach(ai, why) == (GOOD, None, 2)
    assert ai.asked[1][:2] == ai.asked[0]
    assert "{A2}" in ai.asked[1][-1]["content"]


THIN = "Nike {B1}, but it {B2}. Ford {A1}, but it {A2}."


def test_a_list_of_numbers_gets_one_more_try(why: WhyWrong) -> None:
    ai = MadeUpAi(THIN, GOOD)
    assert teach(ai, why) == (GOOD, None, 2)
    assert "like a teacher" in ai.asked[1][-1]["content"]


@pytest.mark.parametrize("second", [THIN, "Buy Ford!", None])
def test_but_it_is_true_so_it_can_stay(why: WhyWrong, second: str | None) -> None:
    text, wrong, _ = teach(MadeUpAi(THIN, second), why)
    assert (text, wrong) == (THIN, None)


def test_curly_quotes_are_no_mistake(why: WhyWrong) -> None:
    assert read(f"{GOOD} Ford had the \u201cgood last week\u201d.", why)[1] is None


def test_two_mistakes_are_enough(why: WhyWrong) -> None:
    ai = MadeUpAi("Hello.", "Hello again.")
    assert teach(ai, why)[1] == "missing"
    assert len(ai.asked) == 2


@pytest.mark.parametrize("answers", [("Hello.", None), (None,)])
def test_a_busy_ai(why: WhyWrong, answers: tuple) -> None:
    ai = MadeUpAi(*answers)
    assert teach(ai, why)[1] is not None
    assert len(ai.asked) == len(answers)


def test_after_a_slow_answer_nobody_waits_again(why: WhyWrong) -> None:
    ai = MadeUpAi("Hello.", seconds=3.5)
    assert teach(ai, why)[1] == "missing"
    assert len(ai.asked) == 1


def test_the_text_is_short() -> None:
    assert LONGEST <= 400


def test_words_that_the_piece_has_already_are_cut() -> None:
    """Seen in the real game: the page would show "turned $1,000 into turned $1,000 into"."""
    why = why_card(card("percent return"), "B", NAMES)
    twice = "Nike turned $1,000 into {B1}. Ford turned $1,000 into {A1}, so it made the most money."
    once = "Nike {B1}. Ford {A1}, so it made the most money."
    assert teach(MadeUpAi(twice, None), why) == (once, None, 1)  # Short, so asked again: busy
    assert read(twice, why) == read(once, why)
    assert read(twice, why)[0].startswith("Nike turned $1,000 into $947. Ford turned $1,000 into")


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Nike fell {B2}.", "Nike {B2}."),
        ("Nike also fell {B2}.", "Nike also {B2}."),
        ("Nike rose {B2}.", "Nike rose {B2}."),  # Another verb is a mistake, and it stays one
        ("Nike had a {B2}.", "Nike had a {B2}."),
        ("Nike befell {B2}.", "Nike befell {B2}."),
        ("Nike fell. {B2}.", "Nike fell. {B2}."),
        ("Nike fell {Z9}.", "Nike fell {Z9}."),
    ],
)
def test_nothing_else_is_cut(why: WhyWrong, before: str, after: str) -> None:
    assert clean(before, why) == after
