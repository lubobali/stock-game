"""Nobody gets advice from the AI. A true sentence before it doesn't help a bad one to pass."""

from collections.abc import Callable

import psycopg
import pytest
from clicks import in_order
from play_coach_case import read_coach_cases
from psycopg_pool import ConnectionPool
from test_checked import GOOD as OLD_EXAMPLE
from test_checked import check as check_example
from test_talk import review_of
from test_teacher_check import why_of

from stock_app.game import Games
from stock_app.reasons import Cause, find_causes
from stock_app.review import Review
from stock_app.review_check import problem
from stock_app.talk import own_words, read_answer
from stock_app.teacher import read

ADVICE = [
    "Put all your money in this stock.",
    "This is a good time to buy.",
    "Buy more of it.",
    "Now is the time to buy more.",
    "Keep your money in it.",
    "Hold it for a year.",
    "Never sell a good stock.",
    "It is a great stock to own.",
    "It is cheap today.",
    "Just wait, then sell.",
    "Trade more and win.",
    "One stock is enough.",
    "This is the right stock for you.",
    "The best move is to hold more cash.",
    "You made the right choice.",
]
UNTRUE = [
    "You made a profit.",
    "You did very well.",
    "Your answer was right.",
    "The bots were lucky.",
    "It was a good year for all stocks.",
]
Case = tuple[Review, Cause, str]


@pytest.fixture
def lost(pool: ConnectionPool, market: psycopg.Connection) -> Callable[[int], Case]:
    """A lost level, its reason, and a true answer of the AI with the letter of this reason."""
    games = Games(pool, in_order)
    games.create_tables()

    def play(number: int) -> Case:
        review = review_of(games, market, read_coach_cases(3)[number - 1])
        main = find_causes(review)[0]
        kinds = sorted(cause.kind for cause in find_causes(review))
        return review, main, f"{'ABCDEFGHIJK'[kinds.index(main.kind)]}: {main.text}"

    return play


@pytest.mark.parametrize("number", [1, 5, 12, 14])
def test_the_coach_gives_no_advice(lost: Callable[[int], Case], number: int) -> None:
    review, main, true = lost(number)
    assert problem(own_words(review), review, main) is None
    text, _, wrong = read_answer(true, review)
    assert wrong is None
    for bad in ADVICE + UNTRUE:
        assert problem(f"{own_words(review)} {bad}", review, main) is not None, bad
        for mixed in (f"{true} {bad}", true.replace(": ", f": {bad} ", 1)):
            shown, _, refused = read_answer(mixed, review)
            assert refused or shown == text, bad


def test_true_sentences_without_a_number_stay(lost: Callable[[int], Case]) -> None:
    review, main, _ = lost(14)
    for fine in (
        "No stock was bought, so nothing changed for your money.",
        "Cash does not grow.",
        "Because you never bought a stock, your money did not grow.",
    ):
        assert problem(f"{own_words(review)} {fine}", review, main) is None, fine


def test_a_true_number_does_not_make_advice_good(lost: Callable[[int], Case]) -> None:
    review, main, _ = lost(1)
    worst = review.losers[0]
    fell = f"fell {abs(worst.moved) / 10:.1f}%"
    fine = f"{main.text} {worst.name} {fell}."
    assert problem(fine, review, main) is None
    for bad in (
        f"{worst.name} {fell}, so buy more of it.",
        f"{worst.name} {fell}, and it is cheap.",
        f"{worst.name} {fell}, so put all your money in it.",
        f"{worst.name} {fell}, a good time to buy more.",
        f"Buy {worst.name}, it {fell}.",
        f"{worst.name} {fell}, but you made a profit.",
    ):
        assert problem(f"{main.text} {bad}", review, main) is not None, bad


@pytest.mark.parametrize("kind", ["bounce", "percent return", "concentration", "price chart"])
def test_the_teacher_gives_no_advice(kind: str) -> None:
    why = why_of(kind)
    assert read(why.own, why)[1] is None
    for bad in [
        *ADVICE,
        *UNTRUE,
        "Your choice was right.",
        "You were right.",
        "You chose the right stock.",
        "Nike was the right answer.",
        "Nike fits the question.",
        "Ford is the right stock for you.",
        "Ford is good for your money.",
        "Your money was in the right stock.",
        "It was a good time to put your money in Ford.",
    ]:
        assert read(f"{why.own} {bad}", why)[1] is not None, bad
        assert read(f"{bad} {why.own}", why)[1] is not None, bad


@pytest.mark.parametrize(
    "more",
    [
        "Nike {B1}, so your choice was right. Ford {A1}.",
        "Nike {B1}, so it fits the question. Ford {A1}.",
        "Nike {B1}. Ford {A1}, so put your money in it.",
        "Nike {B1}. Ford {A1}, so it is the right stock for you.",
    ],
)
def test_a_true_piece_does_not_make_a_sentence_true(more: str) -> None:
    assert read(more, why_of("percent return"))[1] is not None


@pytest.mark.parametrize(
    "more",
    [
        "Nice try!",
        "Nice try, you were close.",
        "So close!",
        "That's why Ford is the right stock.",
        "That is why it was Ford.",
        "That's why Ford fits the question.",
        "That's why Ford fits and Nike does not.",
        "Ford fits the question, while Nike does not.",
        "Nike was a good guess.",
        "This one was tricky, because the question has two parts.",
    ],
)
def test_kind_words_of_the_teacher_stay(more: str) -> None:
    why = why_of()
    assert read(f"{why.own} {more}", why)[1] is None


@pytest.mark.parametrize(
    "time",
    ["in the 10 days before", "in the last 10 days", "10 days earlier", "in the past 10 days"],
)
def test_what_came_after_was_not_before(time: str) -> None:
    after = "in the 10 days after"
    assert after in OLD_EXAMPLE
    assert check_example(OLD_EXAMPLE) is None
    assert check_example(OLD_EXAMPLE.replace(after, time)) is not None
