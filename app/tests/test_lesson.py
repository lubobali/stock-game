"""Our own code finds why a life was lost, in all 20 cases and in every kind of question."""

import psycopg
import pytest
from clicks import in_order
from play_case import Case, name_of, play_case, read_cases
from psycopg_pool import ConnectionPool
from stock_engine.play import Order

from stock_app.checked import problem
from stock_app.game import Games
from stock_app.lesson import Lesson, find_lesson


@pytest.fixture
def games(pool: ConnectionPool, market: psycopg.Connection) -> Games:
    games = Games(pool, in_order, rules=2)
    games.create_tables()
    return games


def lesson_of(games: Games, market: psycopg.Connection, case: Case) -> Lesson:
    return find_lesson(market, play_case(games, market, case, "me"))


@pytest.mark.parametrize("case", read_cases(), ids=lambda case: str(case.id))
def test_the_cases(games: Games, market: psycopg.Connection, case: Case) -> None:
    lesson = lesson_of(games, market, case)
    assert (lesson.reason, lesson.slot) == (case.reason, case.stock)
    if case.asks:
        assert (*lesson.asks[:2], lesson.asks.same_way) == (*case.asks, case.same_way)
        assert name_of(case.stock) in lesson.text
    else:
        assert lesson.asks is None
    # Our own sentence passes the check for the AI, as far as it has numbers.
    if lesson.reason == "lost_most":
        name, amount = lesson.must_say
        said = f"{name} cost you {amount}. You bought it on {lesson.phrases[0]}."
        assert problem(said, lesson.facts, phrases=lesson.phrases, must_say=lesson.must_say) is None


def case(number: int) -> Case:
    return read_cases()[number - 1]


@pytest.mark.parametrize(
    ("number", "text"),
    [
        (
            1,
            "You said Northwind Energy, but the right answer was Summit Software."
            " Summit Software was 2.2% below its highest price of a year."
            " Northwind Energy was 15.0% below its highest price of a year.",
        ),
        (
            10,
            "You said Harbor Coffee, but the right answer was Summit Software."
            " Summit Software fell 2.6% that day and rose 9.7% that month."
            " Harbor Coffee rose 3.1% that day and rose 14.2% that month.",
        ),
        (
            12,
            "You said Bluebird Air, but the right answer was Summit Software."
            " Summit Software made you $100.80 that day. Bluebird Air made you $70.80 that day.",
        ),
        (13, "Harbor Coffee cost you the most: $648.00. You bought it first on day 1."),
        (15, "Northwind Energy cost you the most: $408.00. You bought it first on day 2."),
        (17, "You never bought a stock, so your money did not grow."),
        (18, "You had the same money as a bot, and that does not count as ahead."),
        (20, "None of your stocks lost money, the bots were just better this time."),
    ],
)
def test_our_own_words(games: Games, market: psycopg.Connection, number: int, text: str) -> None:
    assert lesson_of(games, market, case(number)).text == text


def test_the_answer_was_not_my_stock(games: Games, market: psycopg.Connection) -> None:
    """On day 21 the question is about my stocks, and I tap one that I don't have."""
    now = games.start("me", 1)
    while now.day < 21:
        if now.question:
            now = games.answer("me", 1, now.day, now.question.answer)
        now = games.play(
            "me", 1, now.day, [Order(s, "buy", 10) for s in "ABD"] if now.day == 1 else []
        )
    now = games.answer("me", 1, 21, "C")
    assert "Bluebird Air was not one of your stocks." in find_lesson(market, now).text


def test_same_money_only_if_no_stock_lost(games: Games, market: psycopg.Connection) -> None:
    """With a losing stock, the stock is the reason."""
    lost = case(19)._replace(bots=1_019_680)
    assert lesson_of(games, market, lost).reason == "lost_most"
