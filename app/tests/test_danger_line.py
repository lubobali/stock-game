"""Below the danger line a level ends at once. Exactly on the line it goes on."""

import json
from pathlib import Path

import psycopg
import pytest
from clicks import in_order
from copy_progress import BadCopyError, bring_back, check_copy, copy_progress
from fastapi.testclient import TestClient
from made_up_market import NAMES, date_of
from psycopg_pool import ConnectionPool
from stock_engine.play import Order
from test_game import at_the_same_time, rows, saved_days

from stock_app.game import Games, MovedError
from stock_app.market import read_round
from stock_app.progress import Progress
from stock_app.rules import DANGER_LINE
from stock_app.web import create_app

ALL_IN = [Order("A", "buy", 1)]  # One share for all the money, so its price is the money.
RESULTS = "SELECT level, total FROM game.level_results ORDER BY level"


def price(
    market: psycopg.Connection, first_day: int, cents: int, level: int = 1, slot: str = "A"
) -> None:
    """The price of a stock from this day on. Everything that belongs to the prices fits again."""
    market.execute(
        "UPDATE market.level_prices SET cents = %s WHERE slot = %s AND level = %s AND day >= %s",
        [cents, slot, level, first_day],
    )
    round_id = read_round(market, "prices-1", level).round_id
    for table in ("ai_results", "perfect_answers"):
        market.execute(
            f"UPDATE market.{table} SET round_id = %s WHERE level = %s", [round_id, level]
        )


@pytest.fixture
def falling(games: Games, market: psycopg.Connection) -> Games:
    """Ana puts everything into A. On day 4 it falls one cent below the line."""
    price(market, 1, 1_000_000)
    price(market, 4, DANGER_LINE - 1)
    games.start("ana", 1)
    games.play("ana", 1, 1, ALL_IN)
    return games


def test_the_line_is_9500_dollars() -> None:
    assert DANGER_LINE == 950_000


def test_exactly_on_the_line_is_safe(
    games: Games, market: psycopg.Connection, settings: dict[str, str]
) -> None:
    price(market, 1, 1_000_000)
    price(market, 2, DANGER_LINE)
    games.start("ana", 1)
    now = games.play("ana", 1, 1, ALL_IN)
    assert (now.total, now.day, now.finished, now.stopped) == (950_000, 2, False, False)
    assert rows(settings, RESULTS) == []


def test_one_cent_below_ends_the_level(falling: Games, settings: dict[str, str]) -> None:
    falling.play("ana", 1, 2, [])
    now = falling.play("ana", 1, 3, [])
    assert (now.total, now.day, now.finished, now.stopped) == (949_999, 4, True, True)
    assert rows(settings, RESULTS) == [(1, 949_999)]
    assert falling.position("ana") == now
    with pytest.raises(MovedError):
        falling.play("ana", 1, 4, [])
    assert falling.start("ana", 2).level == 2


def test_a_skip_stops_on_the_day_of_the_fall(falling: Games, settings: dict[str, str]) -> None:
    now = falling.skip("ana", 1, 2)
    assert (now.total, now.day, now.stopped) == (949_999, 4, True)
    assert saved_days(settings) == [1, 2, 3]


def test_a_later_rise_does_not_save_a_skip(
    falling: Games, market: psycopg.Connection, pool: ConnectionPool, settings: dict[str, str]
) -> None:
    price(market, 5, 1_000_000)
    now = Games(pool).skip("ana", 1, 2)
    assert (now.total, now.day, now.stopped) == (949_999, 4, True)
    assert rows(settings, RESULTS) == [(1, 949_999)]


def test_a_fall_on_the_last_day_is_a_full_level(
    games: Games, market: psycopg.Connection, settings: dict[str, str]
) -> None:
    price(market, 1, 1_000_000)
    price(market, 30, DANGER_LINE - 1)
    games.start("ana", 1)
    games.play("ana", 1, 1, ALL_IN)
    for day in (2, 7, 12, 17, 22):
        games.skip("ana", 1, day)
    now = games.skip("ana", 1, 27)
    assert (now.day, len(now.days), now.finished, now.stopped) == (30, 30, True, False)
    assert rows(settings, RESULTS) == [(1, 949_999)]


def test_two_clicks_at_the_same_moment_stop_it_once(
    falling: Games, settings: dict[str, str]
) -> None:
    answers = at_the_same_time(*[lambda: falling.skip("ana", 1, 2)] * 4)
    assert sorted(type(answer).__name__ for answer in answers) == ["MovedError"] * 3 + ["Position"]
    assert rows(settings, RESULTS) == [(1, 949_999)]


def test_a_level_from_before_the_line_stays_as_it_was(
    falling: Games, market: psycopg.Connection
) -> None:
    """It fell below the line long ago, when there was none, and was played to its end."""
    market.execute(
        "INSERT INTO game.days (player, game, level, day, orders)"
        " SELECT 'ana', 1, 1, day, '[]' FROM generate_series(2, 29) AS day"
    )
    market.execute("INSERT INTO game.level_results VALUES ('ana', 1, 1, 949999)")
    now = falling.position("ana")
    assert now is not None
    assert (now.day, len(now.days), now.finished, now.stopped) == (30, 30, True, False)


def test_everybody_is_compared_on_the_day_of_the_stop(
    falling: Games, market: psycopg.Connection, pool: ConnectionPool
) -> None:
    falling.skip("ana", 1, 2)
    market.execute("UPDATE market.ai_days SET total = 940000 WHERE player = 'Grok' AND day = 4")
    app = create_app(Progress(pool), pool, pick=in_order)
    with TestClient(app, headers={"X-Forwarded-User": "ana"}) as client:
        state, scores = client.get("/api/state").json(), client.get("/api/scores").json()
        result = client.get("/api/result?level=1").json()
    assert (state["today"], state["next_level"], state["finished_level"]) == (None, 2, 1)
    assert state["scores"] == {"levels": 1, "profit": -50_001}
    assert scores["levels"] == [
        {"level": 1, "practice": False, "profit": -50_001, "place": 4, "beaten": 1}
    ]
    assert {one["name"]: one["total"] for one in result["race"]}["Grok"] == 940_000
    assert result["stocks"][0]["profit"] == -50_001
    assert result["stocks"][0]["left"] == 1
    assert (result["day"], result["last_date"]) == (4, date_of(4).isoformat())
    assert (result["stopped"], result["kept"], result["hearts"]) == (True, False, 2)
    assert result["worst"] == {"name": NAMES[0], "profit": -50_001}


def test_a_copy_with_a_stopped_level_comes_back(
    falling: Games, settings: dict[str, str], pool: ConnectionPool, tmp_path: Path
) -> None:
    before = falling.skip("ana", 1, 2)
    falling.start("ana", 2)
    with pool.connection() as connection:
        copy = copy_progress(connection, tmp_path)
        connection.execute("DROP SCHEMA game CASCADE")
        falling.create_tables()
        assert bring_back(connection, copy) == 3
    assert falling.levels("ana", 1)[0] == before


def test_a_copy_with_a_short_level_that_won_is_refused(
    falling: Games, pool: ConnectionPool, tmp_path: Path
) -> None:
    """Only a loss can end a level early."""
    falling.skip("ana", 1, 2)
    with pool.connection() as connection:
        connection.execute("UPDATE game.level_results SET total = 1000000")
        with pytest.raises(BadCopyError, match="too early"):
            copy_progress(connection, tmp_path)
    [file] = tmp_path.glob("*.json")
    assert json.loads(file.read_text())["level_results"][0]["total"] == 1_000_000
    with pytest.raises(BadCopyError):
        check_copy(file)
