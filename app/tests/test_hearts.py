"""Hearts and the goal of a level. Nothing of them is saved: they are counted from the results."""

from collections.abc import Callable

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool
from stock_engine.play import Order
from test_danger_line import price

from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.rules import DANGER_LINE, Ended, keeps_heart
from stock_app.saves import ended_levels
from stock_app.web import create_app

pytestmark = pytest.mark.cash_is_fine

Ask = Callable[[], dict]


@pytest.fixture
def state(games: Games, pool: ConnectionPool) -> Ask:
    client = TestClient(
        create_app(Progress(pool), pool, first_buy=0), headers={"X-Forwarded-User": "ana"}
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
    for day in range(1, 30, 5):
        games.skip(player, level, day)


@pytest.mark.parametrize(
    ("total", "beaten", "stopped", "kept"),
    [
        (1_010_000, 0, False, True),  # $100 of profit is enough.
        (1_009_999, 1, False, False),
        (1_000_000, 1, False, False),
        (1_000_000, 2, False, True),
        (990_000, 2, False, True),
        (990_000, 1, False, False),
        (DANGER_LINE, 2, False, True),
        (DANGER_LINE - 1, 4, False, False),
        (DANGER_LINE - 1, 4, True, False),
    ],
)
def test_when_a_heart_is_kept(total: int, beaten: int, stopped: bool, kept: bool) -> None:
    assert keeps_heart(total, beaten, stopped=stopped) is kept


def test_a_new_player_has_3_hearts(state: Ask) -> None:
    assert state()["hearts"] == 3
    assert state()["rules"] == {
        "hearts": 3,
        "line": 950_000,
        "bots": 2,
        "profit": 10_000,
        "first_buy": 0,
    }


def test_a_missed_goal_costs_one_heart(
    games: Games, market: psycopg.Connection, state: Ask
) -> None:
    bots(market, 1_000_000, 1_000_000, 1_000_000, 999_999)  # A tie is not a win.
    games.start("ana", 1)
    assert state()["hearts"] == 3
    wait(games, 1)
    assert state()["hearts"] == 2
    assert state()["hearts"] == 2  # Also after a reload.
    games.start("ana", 2)
    assert state()["hearts"] == 2


def test_two_beaten_bots_keep_the_heart(
    games: Games, market: psycopg.Connection, state: Ask
) -> None:
    bots(market, 1_000_000, 1_000_000, 999_999, 999_999)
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
    assert ended == [Ended(DANGER_LINE - 1, beaten=4, stopped=True)]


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
    assert state()["scores"]["levels"] == 1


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


def test_is_the_goal_reached_today(games: Games, market: psycopg.Connection, state: Ask) -> None:
    games.start("ana", 1)
    assert state()["today"]["goal"] is False  # Everybody has the same money.
    bots(market, 1_000_001, 999_999, 1_000_000, 999_999, day=1)
    assert state()["today"]["goal"] is True
