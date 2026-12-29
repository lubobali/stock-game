"""The words of the AI between our true pieces: the bad ones are found, the good ones pass."""

from random import Random

import pytest
from test_after import NAMES
from test_why_wrong import card
from test_why_wrong_by_chance import past

from stock_app.cards import Kind
from stock_app.patterns import possible
from stock_app.teacher import read, what_to_change
from stock_app.why_card import why_card
from stock_app.why_parts import WhyWrong

STOCKS = ("COST", "MAR", "DIS", "LULU", "JNJ")
B = "Nike had a bad month too, but then it also {B2}."
A = "Ford {A1}, but it {A2}."


def why_of(kind: Kind = "bounce") -> WhyWrong:
    return why_card(card(kind), "B", NAMES)


@pytest.mark.parametrize(
    "text",
    [
        f"{B} {A}",
        f"Close! {B} Ford had a bad month, but then it {{A2}}.",
        f"So close! {B} Ford is the one that turned around: after a bad month it {{A2}}.",
        f"{B} {A} That is why Ford fits and Nike does not.",
        "Both had a bad month. But Nike {B2}, and Ford {A2}.",
        f"Nike was a good guess, but it {{B2}}. {A}",
        f'Nice try! {B} {A} So Ford fits the "bad month, but a good last week" condition.',
        f"Nike's month was bad too, but it {{B2}}. {A}",
    ],
)
def test_a_good_text_passes(text: str) -> None:
    assert read(text, why_of())[1] is None


@pytest.mark.parametrize(
    ("text", "wrong"),
    [
        # A piece in the wrong place
        ("Nike {A2}. Ford {B2}.", "place"),
        (f"{B} Ford had a bad month {{A1}} and then it {{A2}}.", "place"),
        (f"{B} Ford {{A2}} last week.", "place"),
        (f"{B} {{A2}} was Ford.", "place"),
        # Not true, or not in the facts
        (f"Nike had a good month, but then it {{B2}}. {A}", "way"),
        (f"{B} Ford fell in the last week, and it {{A2}}.", "way"),
        (f"{B} Ford did not fall in the last month, and it {{A2}}.", "way"),
        (f"{B} Ford had no bad month, but it {{A2}}.", "way"),
        (f"{B} {A} Ford rose today.", "way"),
        (f"{B} {A} Nike was good.", "way"),
        # Advice, promises, guesses, reasons, feelings, lives and levels
        (f"{B} {A} You should buy Ford.", "word"),
        (f"{B} {A} Ford will rise.", "word"),
        (f"{B} {A} Next time look at the week.", "word"),
        (f"{B} {A} Investors liked its new cars.", "word"),
        (f"{B} {A} It took your last life.", "word"),
        (f"{B} {A} Try the level again.", "word"),
        # A company that is not in the question
        (f"{B} {A} Tesla was not like that.", "word"),
        # Comparing where the question does not compare
        (f"{B} {A} Ford was the more normal one.", "more"),
        (f"{B} {A} Nike was the biggest.", "most"),
    ],
)
def test_a_bad_text_is_found(text: str, wrong: str) -> None:
    assert read(text, why_of())[1] == wrong


@pytest.mark.parametrize(
    ("more", "wrong"),
    [
        ("So Ford was the bigger surprise.", None),
        ("Nike was the bigger surprise.", "more"),
        ("Nike surprised us the most.", "most"),
        ("Ford surprised us the most.", None),
        ("Ford was not the most.", "most"),
        ("Ford was the smaller surprise.", "more"),
    ],
)
def test_only_the_right_stock_is_the_most(more: str, wrong: str | None) -> None:
    text = f"Nike {{B1}}, and it {{B2}}. Ford {{A1}}, but it {{A2}}. {more}"
    assert read(text, why_of("volatility"))[1] == wrong


@pytest.mark.parametrize(
    ("more", "wrong"),
    [
        ("Ford cost less than 1 week ago.", None),
        ("Nike cost less than 1 week ago.", "more"),
        ("Nike did not cost less.", None),
        ("Ford did not cost less.", "more"),
    ],
)
def test_less_money_is_only_said_of_the_right_stock(more: str, wrong: str | None) -> None:
    why = why_of("weekly return")
    assert read(f"{why.own} {more}", why)[1] == wrong


@pytest.mark.parametrize(
    ("kind", "more", "wrong"),
    [
        ("percent return", "So Ford was the best.", None),
        ("percent return", "So Nike was the best.", "most"),
        ("bounce", "So Ford was the best.", "word"),  # Here it would praise the stock
        ("concentration", "So the loss would be bigger with Ford.", None),
        ("concentration", "So the loss would be bigger with Nike.", "more"),
        ("concentration", "Ford had a loss.", "way"),  # The question only imagines it
        ("bounce", "So the loss would be bigger with Ford.", "word"),
    ],
)
def test_some_words_only_fit_to_one_question(kind: Kind, more: str, wrong: str | None) -> None:
    why = why_of(kind)
    assert read(f"{why.own} {more}", why)[1] == wrong


@pytest.mark.parametrize(
    ("more", "wrong"),
    [
        ("Ford {A1}, which matches the fall-then-rise shape.", None),  # Seen in the real game
        ("Ford {A1}, so it fell first and then it rose.", None),
        ("Ford {A1}. Nike fell after that.", None),
        ("Ford {A1}. Nike rose after that.", "way"),
        ("Ford {A1}. Ford did not rise.", "way"),
    ],
)
def test_the_way_of_a_chart(more: str, wrong: str | None) -> None:
    assert read(f"Nike {{B1}}. {more}", why_of("price chart"))[1] == wrong


@pytest.mark.parametrize(
    ("more", "wrong"),
    [
        ("Nike was a reasonable guess.", None),
        ("Nike was a thoughtful guess.", None),
        ("Nike was reasonable.", "word"),  # Not a word about the stock itself
        ("Ford made the most profit.", None),
        ("Nike made the most profit.", "most"),
        ("Nike made a profit.", "word"),  # It lost money here
        ("Ford may be hit.", "word"),
    ],
)
def test_words_from_practice(more: str, wrong: str | None) -> None:
    why = why_of("percent return")
    assert read(f"{why.own} {more}", why)[1] == wrong


def test_the_ai_hears_which_words_are_wrong() -> None:
    text = f"{B} {A} Investors should cheer."
    assert "Do not use these words: cheer, investors, should." in what_to_change(
        text, "word", why_of()
    )


@pytest.mark.parametrize("seed", range(4))
def test_our_own_texts_pass_by_chance(seed: int) -> None:
    """If they did not, the check would refuse true texts of the AI too."""
    chance, seen = Random(seed), 0
    names = dict(zip("ABCDE", ("Costco", "Marriott", "Disney", "Lululemon", "J&J"), strict=True))
    for _ in range(25):
        stocks = {slot: past(chance, one) for slot, one in zip("ABCDE", STOCKS, strict=True)}
        mine = {slot: chance.randint(0, 9) for slot in "ABCDE"}
        for one in possible(stocks, mine, {"WMT": "Walmart"}):
            for given in {*one.cells} - {one.answer}:
                why = why_card(one, given, names)
                assert read(why.own, why) == (why.text, None), why.text
                seen += 1
    assert seen > 100
