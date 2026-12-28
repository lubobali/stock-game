"""Hearts and the goal of a level. The verdict is saved, and hearts are counted from it."""

from collections.abc import Callable

import psycopg
import pytest
from clicks import SKIPS, app_in_order
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool
from stock_engine.play import Order
from test_danger_line import price

from stock_app.game import Games
from stock_app.rules import DANGER_LINE, Ended
from stock_app.saves import ended_levels

Ask = Callable[[], dict]


@pytest.fixture
def state(games: Games, pool: ConnectionPool) -> Ask:
    client = TestClient(
        app_in_order(pool),
        headers={"X-Forwarded-User": "ana"},
    )
    return lambda: client.get("/api/state").json()


def bots(market: psycopg.Connection, *totals: int, day: int = 30, level: int = 1) -> None:
    for name, total in zip(("ChatGPT", "Claude", "Grok", "DeepSeek"), totals, strict=True):
        market.execute(
            "UPDATE market.ai_days SET total = %s WHERE player = %s AND day = %s AND level = %s",
            [total, name, day, level],
        )
        if day == 30:
            market.execute(
                "UPDATE market.ai_results SET total = %s WHERE player = %s AND level = %s",
                [total, name, level],
            )


def wait(games: Games, level: int, player: str = "ana") -> None:
    """Do nothing for the whole level: it ends with exactly $10,000."""
    games.start(player, level)
    for day in SKIPS:
        games.skip(player, level, day)


def test_a_new_player_has_3_hearts(state: Ask) -> None:
    assert state()["hearts"] == 3
    assert state()["rules"] == {
        "hearts": 3,
        "line": 950_000,
        "bots": [1, 2, 3, 4, 4],
    }


def test_a_missed_goal_costs_one_heart(
    games: Games, market: psycopg.Connection, state: Ask
) -> None:
    bots(market, *[1_000_000] * 4)  # A tie is not a win.
    games.start("ana", 1)
    assert state()["hearts"] == 3
    wait(games, 1)
    assert state()["hearts"] == 2
    assert state()["hearts"] == 2  # Also after a reload.
    games.start("ana", 2)
    assert state()["hearts"] == 2


def test_one_beaten_bot_keeps_the_heart(
    games: Games, market: psycopg.Connection, state: Ask
) -> None:
    bots(market, 1_000_000, 1_000_000, 1_000_000, 999_999)
    wait(games, 1)
    assert state()["hearts"] == 3


def test_a_stop_costs_one_heart_even_if_the_bots_are_worse(
    games: Games, market: psycopg.Connection, state: Ask
) -> None:
    """The bots are counted on the day of the stop, not on day 30."""
    price(market, 1, 1_000_000)
    price(market, 4, DANGER_LINE - 1)
    bots(market, 1, 1, 1, 1, day=4)
    games.start("ana", 1)
    games.play("ana", 1, 1, [Order("A", "buy", 1)])
    games.skip("ana", 1, 2)
    assert state()["hearts"] == 2
    bots(market, *[1_100_000] * 4, day=30)
    ended = ended_levels(market, "ana", 1, 1)
    assert ended == [Ended(DANGER_LINE - 1, 4, passed=False, why="danger", lost=1)]


def test_hearts_are_never_below_0(games: Games, market: psycopg.Connection, state: Ask) -> None:
    for level in (1, 2, 3):
        bots(market, *[1_100_000] * 4, level=level)
        wait(games, level)
        assert state()["hearts"] == 3 - level


def test_every_player_has_own_hearts(games: Games, market: psycopg.Connection, state: Ask) -> None:
    bots(market, *[1_100_000] * 4)
    for player in ("aaa", "ana", "ben"):
        wait(games, 1, player)
    assert state()["hearts"] == 2
    assert state()["scores"]["tries"] == 1


@pytest.mark.parametrize(
    ("money", "left", "close"),
    [
        (1_000_000, 50_000, False),
        (975_000, 25_000, False),
        (974_999, 24_999, True),
        (950_000, 0, True),
    ],
)
def test_how_far_the_line_is(
    games: Games, market: psycopg.Connection, state: Ask, money: int, left: int, close: bool
) -> None:
    price(market, 1, 1_000_000)
    price(market, 2, money)
    games.start("ana", 1)
    games.play("ana", 1, 1, [Order("A", "buy", 1)])
    today = state()["today"]
    assert (today["left"], today["close"]) == (left, close)
