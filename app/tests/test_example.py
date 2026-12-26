"""The search for a similar moment: the right one, only from the past, and only after the answer."""

from math import dist

import psycopg
import pytest
from build_library import CREATE, build
from clicks import in_order
from fastapi.testclient import TestClient
from made_up_market import SLOTS, date_of
from play_case import Case, play_case, read_cases
from psycopg_pool import ConnectionPool
from stock_engine.play import Order

from stock_app.example import find, numbers_of, show_example
from stock_app.facts import Facts, read_facts
from stock_app.game import Games
from stock_app.library import CLOSE, SIZES, direction, vector
from stock_app.position import Position
from stock_app.progress import Progress
from stock_app.web import create_app
from stock_app.words import similar

MOVES = ("today", "week", "month", "year")
WITH_SEARCH = [case for case in read_cases() if case.asks]


@pytest.fixture
def games(pool: ConnectionPool, market: psycopg.Connection) -> Games:
    games = Games(pool, in_order)
    games.create_tables()
    return games


def fill(connection: psycopg.Connection, case: Case, level: int, asked: Facts) -> None:
    """The library has only the examples of this case."""
    connection.execute(CREATE)
    connection.execute("DELETE FROM market.examples")
    own = dict(
        connection.execute("SELECT name, stock FROM market.levels WHERE level = %s", [level])
    )
    for old in case.library:
        numbers = old.numbers(asked)
        ways = [direction(name, getattr(numbers, name)) for name in MOVES]
        connection.execute(
            f"INSERT INTO market.examples VALUES ({', '.join(['%s'] * 15)})",
            [
                *("prices-1", own.get(old.name, old.name), old.name),
                *(old.began_on(case.asks[1]), old.ended_on(case.asks[1])),
                *(*numbers, old.after, ways, vector(numbers)),
            ],
        )


@pytest.mark.parametrize("case", WITH_SEARCH, ids=lambda case: str(case.id))
def test_the_cases(games: Games, market: psycopg.Connection, case: Case) -> None:
    now = play_case(games, market, case, "me")
    slot, day = case.asks
    fill(market, case, now.level, read_facts(market, "prices-1", now.level, day)[slot])
    found = find(market, now, slot, day, case.same_way)
    assert (found.name if found else None) == case.example


@pytest.fixture
def ended(games: Games, market: psycopg.Connection) -> Position:
    """A level on day 30, with the library of the whole market."""
    build(market)
    now = games.start("me", 1)
    while not now.finished:
        if now.question:
            now = games.answer("me", 1, now.day, now.question.answer)
        now = games.skip("me", 1, now.day)
    return now


def by_hand(library: list[tuple], asked: Facts, day: int, names: tuple[str, ...]) -> tuple | None:
    """The same search without the database: look at every example."""

    def away(facts: Facts) -> float:
        return dist(*([n / s for n, s in zip(f, SIZES, strict=True)] for f in (facts, asked)))

    def sign(number: int) -> int:
        return (number > 0) - (number < 0)

    fits = [
        (round(away(Facts(*facts)), 3), when, stock)
        for stock, when, ended, *facts in library
        if ended < date_of(day)
        and not stock.startswith("MADE1")
        and all(sign(getattr(Facts(*facts), n)) == sign(getattr(asked, n)) for n in names)
    ]
    best = min(fits, default=None)
    return best[1:] if best and best[0] <= CLOSE else None


def test_the_same_as_a_full_search(ended: Position, market: psycopg.Connection) -> None:
    library = market.execute(
        "SELECT stock, date, ended, today, week, month, year, calm, high, busy FROM market.examples"
    ).fetchall()
    results = []
    for day in (1, 11, 21, 30):
        for slot, asked in read_facts(market, "prices-1", 1, day).items():
            for names in ((), ("week",), ("today", "month")):
                found = find(market, ended, slot, day, names)
                results.append((found.date, found.stock) if found else None)
                assert results[-1] == by_hand(library, asked, day, names), (day, slot, names)
    assert None in results
    assert len(set(results)) > 10


def test_nothing_from_later_changes_the_answer(ended: Position, market: psycopg.Connection) -> None:
    def every() -> list:
        return [find(market, ended, slot, day, ("week",)) for slot in SLOTS for day in (1, 11)]

    before = every()
    assert any(before)
    market.execute(
        "UPDATE market.examples SET (today, week, month, year, calm, high, busy, after, numbers)"
        " = (1, 1, 1, 1, 1, 1, 1, 999, (SELECT numbers FROM market.examples LIMIT 1))"
        " WHERE ended >= %s",
        [date_of(11)],
    )
    market.execute(
        "UPDATE market.price_history SET cents = cents * 2 WHERE date > %s", [date_of(11)]
    )
    assert every() == before


def test_a_day_that_has_not_come_is_refused(games: Games, market: psycopg.Connection) -> None:
    now = games.start("me", 1)
    with pytest.raises(ValueError, match="not come"):
        find(market, now, "A", 2, ())


def test_without_a_library_nothing_is_found(games: Games, market: psycopg.Connection) -> None:
    now = games.start("me", 1)
    assert find(market, now, "A", 1, ()) is None


def test_the_page_gets_it_only_after_the_right_answer(
    pool: ConnectionPool, games: Games, market: psycopg.Connection
) -> None:
    build(market)
    with TestClient(create_app(Progress(pool), pool, games, local_player="me")) as client:
        asked = {"step": 1, "day": 1}
        assert client.get("/api/example", params=asked).status_code == 409
        now = games.start("me", 1)
        assert client.get("/api/example", params=asked).status_code == 404
        games.answer("me", 1, 1, now.question.answer)
        example = client.get("/api/example", params=asked).json()
        assert set(example) == {"name", "date", "after", "dates", "prices", "text"}
        assert len(example["prices"]) == len(example["dates"]) == 21
        assert example["dates"][10] == example["date"]
        assert example["dates"][-1] < client.get("/api/state").json()["today"]["date"]
        old, new = example["prices"][10], example["prices"][20]
        assert example["after"] == pytest.approx(1000 * (new - old) / old, abs=0.51)
        assert client.get("/api/example", params={"step": 1, "day": 11}).status_code == 404
        games.start("ana", 1)
        lost = next(slot for slot in SLOTS if slot != now.question.answer)
        games.answer("ana", 1, 1, lost)
    with TestClient(create_app(Progress(pool), pool, games, local_player="ana")) as client:
        assert client.get("/api/example", params=asked).status_code == 404


def test_the_example_goes_the_same_way(
    games: Games, market: psycopg.Connection, pool: ConnectionPool
) -> None:
    """On day 11 the hints are about moves, on day 21 it is my money of today."""
    build(market)
    now = games.start("me", 1)
    market.execute("UPDATE market.examples SET directions = '{today same}'")
    seen = []
    while now.day < 22:
        if now.question:
            now = games.answer("me", 1, now.day, now.question.answer)
            moves = [n for n in numbers_of(now.asked[-1].question) if n in MOVES]
            seen.append((now.asked[-1].question.kind, moves))
            assert (show_example(market, now, now.day) is None) == bool(moves)
        orders = [Order(slot, "buy", 10) for slot in "ABC"] if now.day == 12 else []
        now = games.play("me", 1, now.day, orders)
    assert seen == [("risk", []), ("detective", ["today", "month"]), ("portfolio", ["today"])]


def test_no_move_fits_only_no_move() -> None:
    assert [direction("week", n) for n in (-1, 0, 1)] == ["week fell", "week same", "week rose"]


def test_the_sentences() -> None:
    then = Facts(-21, 0, 34, -100, 9, 0, 25)
    now = Facts(-1, 5, 40, -200, 11, 32, 10)
    assert similar("Pepsi", then, "Nike", now, ["today", "calm"]) == (
        "Pepsi fell 2.1% that day and moved 0.9% on a normal day."
        " Nike fell 0.1% today and moves 1.1% on a normal day."
    )
    assert similar("Pepsi", then, "Nike", now, ["week", "month", "year"]) == (
        "Pepsi did not change that week and rose 3.4% that month and fell 10.0% that year."
        " Nike rose 0.5% this week and rose 4.0% this month and fell 20.0% this year."
    )
    assert similar("Pepsi", then, "Nike", now, ["high", "busy"]) == (
        "Pepsi was at its highest price of a year and was traded 2.5 times as much as"
        " usual. Nike is 3.2% below its highest price of a year and is traded 1.0 times as much as"
        " usual."
    )
