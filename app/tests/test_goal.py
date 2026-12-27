"""Ahead of 1, 2, 3, 4 and 4 bots. A lost heart: the same level again, with other stocks."""

from collections.abc import Callable, Iterator

import psycopg
import pytest
from clicks import KnowsAll, in_order, to_the_end
from fastapi.testclient import TestClient
from made_up_market import add_ai_results, add_prices
from psycopg_pool import ConnectionPool
from test_danger_line import ALL_IN, price
from test_game import at_the_same_time, rows
from test_hearts import bots

from stock_app.game import Games, MovedError
from stock_app.progress import Progress
from stock_app.rules import BOTS, DANGER_LINE, HEARTS, why_lost
from stock_app.web import create_app

ANA = {"X-Forwarded-User": "ana"}
SETS = 8  # One more than a game can need
CASH = 1_000_000
END = "SELECT level, passed, why FROM game.level_results ORDER BY finished_at"
Get = Callable[[str], dict]


@pytest.fixture
def many(games: Games, market: psycopg.Connection) -> psycopg.Connection:
    """Eight sets. In all of them every bot has less money than a player who does nothing."""
    add_prices(market, "prices-8", levels=SETS, change=10)
    add_ai_results(market, "ai-8", levels=SETS, change=10)
    for level in range(1, SETS + 1):
        beat(market, 4, level)
    return market


def beat(market: psycopg.Connection, count: int, level: int) -> None:
    """In this set a player with $10,000 is ahead of so many bots."""
    bots(market, *[CASH - 1] * count, *[CASH + 1] * (4 - count), level=level)


@pytest.fixture
def get(games: Games, pool: ConnectionPool) -> Iterator[Get]:
    app = create_app(Progress(pool), pool, KnowsAll(pool, in_order))
    with TestClient(app, headers=ANA) as client:
        yield lambda path: client.get(f"/api/{path}").json()


def test_the_numbers_of_the_story() -> None:
    assert (BOTS, HEARTS) == ((1, 2, 3, 4, 4), 3)


@pytest.mark.parametrize(
    ("total", "beaten", "need", "why"),
    [
        (CASH, 1, 1, None),
        (CASH, 0, 1, "bots"),
        (5 * CASH, 3, 4, "bots"),  # A big profit alone is not enough.
        (DANGER_LINE, 1, 1, None),
        (DANGER_LINE - 1, 4, 1, "danger"),
        (DANGER_LINE - 1, 0, 1, "danger"),  # Both happened, and it is one event.
    ],
)
def test_the_verdict(total: int, beaten: int, need: int, why: str | None) -> None:
    assert why_lost(total, beaten, need) == why


def test_every_level_needs_its_number_of_bots(
    games: Games, many: psycopg.Connection, get: Get, settings: dict[str, str]
) -> None:
    """Exactly enough in every level: five levels, five passed, and the game is won."""
    for step, need in enumerate(BOTS, start=1):
        beat(many, need, step)
        games.start("ana", step)
        today = get("state")["today"]
        assert (today["step"], today["level"], today["bots"]) == (step, step, need)
        assert to_the_end(games, "ana", step).stage == step
    state = get("state")
    assert (state["over"], state["hearts"]) == ("won", 3)
    assert (state["next_game"], state["next_step"], state["next_level"]) == (2, 1, 1)
    assert state["scores"] == {"tries": 5, "passed": 5, "profit": 0}
    assert {why for _, _, why in rows(settings, END)} == {None}


@pytest.mark.parametrize("step", [1, 2, 3, 4, 5])
def test_one_bot_too_few_is_the_same_level_again(
    games: Games, many: psycopg.Connection, get: Get, settings: dict[str, str], step: int
) -> None:
    beat(many, BOTS[step - 1] - 1, step)
    for earlier in range(1, step + 1):
        to_the_end(games, "ana", earlier)
    assert rows(settings, END)[-1] == (step, False, "bots")
    state = get("state")
    assert (state["hearts"], state["over"]) == (2, None)
    assert (state["next_step"], state["next_level"], state["again"]) == (step + 1, step, True)
    again = games.start("ana", step + 1)
    assert (again.stage, again.level, again.day, again.total) == (step, step + 1, 1, CASH)
    assert (get("state")["today"]["level"], get("state")["again"]) == (step, False)


def test_the_same_money_is_not_ahead(
    games: Games, many: psycopg.Connection, settings: dict[str, str]
) -> None:
    bots(many, *[CASH] * 4)
    to_the_end(games, "ana", 1)
    assert rows(settings, END) == [(1, False, "bots")]


def test_the_longest_game_has_7_tries_with_7_different_sets(
    games: Games, many: psycopg.Connection, get: Get, settings: dict[str, str]
) -> None:
    """Two hearts lost, five levels passed."""
    for step in (2, 5):
        beat(many, 0, step)
    stages = [to_the_end(games, "ana", step).stage for step in range(1, 8)]
    assert stages == [1, 2, 2, 3, 4, 4, 5]
    assert (get("state")["over"], get("state")["hearts"]) == ("won", 1)
    assert len({level for level, _, _ in rows(settings, END)}) == 7
    with pytest.raises(MovedError):
        games.start("ana", 8)
    scores = get("scores")
    assert [(one["step"], one["level"], one["passed"]) for one in scores["levels"]] == [
        *[(1, 1, True), (2, 2, False), (3, 2, True), (4, 3, True)],
        *[(5, 4, False), (6, 4, True), (7, 5, True)],
    ]
    [game] = scores["games"]
    assert (game["tries"], game["passed"], game["over"]) == (7, 5, "won")


def test_three_lost_hearts_end_the_game(games: Games, many: psycopg.Connection, get: Get) -> None:
    """One passed level, then three times too few bots."""
    for step in (2, 3, 4):
        beat(many, 1, step)
    for step in range(1, 5):
        to_the_end(games, "ana", step)
    state = get("state")
    assert (state["over"], state["hearts"], state["again"]) == ("lost", 0, False)
    assert (state["next_game"], state["next_step"], state["next_level"]) == (2, 1, 1)
    assert state["scores"] == {"tries": 4, "passed": 1, "profit": 0}
    with pytest.raises(MovedError):
        games.start("ana", 5)
    assert games.start("ana", 1, 2).stage == 1


def test_an_older_game_never_counts_in_a_new_one(
    games: Games, many: psycopg.Connection, get: Get
) -> None:
    """Two levels passed and three lives lost in game 1. In game 2 the first try is lost."""
    for step in (3, 4, 5, 6):
        beat(many, 0, step)
    for step in range(1, 6):
        to_the_end(games, "ana", step)
    assert get("state")["over"] == "lost"
    assert to_the_end(games, "ana", 1, 2).stage == 1
    assert games.start("ana", 2, 2).stage == 1
    assert (get("state")["today"]["level"], get("state")["today"]["bots"]) == (1, 1)
    playing = get("scores")["playing"]
    assert (playing["step"], playing["level"]) == (2, 1)


def test_the_result_says_the_level_and_the_goal(
    games: Games, many: psycopg.Connection, get: Get
) -> None:
    beat(many, 1, 2)
    for step in (1, 2):
        to_the_end(games, "ana", step)
    result = get("result?step=2")
    assert (result["step"], result["level"], result["bots"]) == (2, 2, 2)
    assert (result["passed"], result["why"], result["beaten"]) == (False, "bots", 1)
    assert (get("result?step=1")["passed"], get("result?step=1")["hearts"]) == (True, 3)


def test_the_goal_line_of_today(games: Games, many: psycopg.Connection, get: Get) -> None:
    games.start("ana", 1)
    today = get("state")["today"]
    assert (today["bots"], today["beaten"]) == (1, 0)  # On day 1 all have the same money.
    bots(many, CASH + 1, CASH - 1, CASH, CASH - 1, day=4)
    games.skip("ana", 1, 1)
    today = get("state")["today"]
    assert (today["bots"], today["beaten"]) == (1, 2)


def test_two_last_clicks_at_the_same_moment_are_one_end(
    games: Games, many: psycopg.Connection, settings: dict[str, str]
) -> None:
    beat(many, 0, 1)
    now = games.start("ana", 1)
    while now.day < 26:
        now = games.skip("ana", 1, now.day)
    answers = at_the_same_time(*[lambda: games.skip("ana", 1, 26)] * 4)
    assert sum(isinstance(answer, MovedError) for answer in answers) == 3
    assert rows(settings, END) == [(1, False, "bots")]
    again = at_the_same_time(*[lambda: games.start("ana", 2)] * 4)
    assert {(one.stage, one.step, one.level) for one in again} == {(1, 2, 2)}


CLOSE_BY = DANGER_LINE + 24_999


@pytest.fixture
def share(games: Games, market: psycopg.Connection) -> psycopg.Connection:
    """One share of A for all the money. On day 6 it is close to the line, by one cent."""
    price(market, 1, CASH)
    price(market, 6, CLOSE_BY)
    games.start("ana", 1)
    games.play("ana", 1, 1, ALL_IN)
    games.skip("ana", 1, 2)
    return market


def test_a_skip_stops_close_to_the_danger_line(games: Games, share: psycopg.Connection) -> None:
    now = games.skip("ana", 1, 4)
    assert (now.day, now.total, now.finished) == (6, CLOSE_BY, False)


def test_close_to_the_line_a_skip_is_one_day(
    games: Games, share: psycopg.Connection, get: Get
) -> None:
    """Also if the next day is safe again. The page shows no skip button then."""
    assert get("state")["today"]["skip"] == 5
    games.skip("ana", 1, 4)
    assert (get("state")["today"]["skip"], get("state")["today"]["close"]) == (1, True)
    price(share, 7, CASH)
    fresh = KnowsAll(games._pool, in_order)
    assert fresh.skip("ana", 1, 6).day == 7
    assert fresh.skip("ana", 1, 7).day == 11


def test_not_that_close_is_no_stop(games: Games, share: psycopg.Connection) -> None:
    price(share, 6, CLOSE_BY + 1)
    fresh = Games(games._pool, in_order)
    assert fresh.skip("ana", 1, 4).day == 9
    price(share, 9, CLOSE_BY + 1)  # Exactly $250 left: a skip goes on to the next question.
    assert Games(games._pool, in_order).skip("ana", 1, 9).day == 11


def test_a_skip_never_stops_on_the_way_when_the_level_is_over(
    games: Games, share: psycopg.Connection, settings: dict[str, str]
) -> None:
    """Close on day 30: the level is over, and it counts as a full one."""
    price(share, 4, CASH)
    price(share, 30, CLOSE_BY)
    fresh = KnowsAll(games._pool, in_order)
    now = to_the_end(fresh, "ana", 1)
    assert (now.day, len(now.days), now.finished) == (30, 30, True)
    assert len(rows(settings, END)) == 1
