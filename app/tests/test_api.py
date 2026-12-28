"""The requests of the game, as a browser sends them."""

from collections.abc import Iterator

import psycopg
import pytest
from clicks import SKIPS, app_in_order
from fastapi.testclient import TestClient
from httpx2 import Response
from made_up_market import HISTORY, NAMES, add_ai_results, add_prices, cents, date_of
from psycopg_pool import ConnectionPool

from stock_app.game import Games

ANA = {"X-Forwarded-User": "ana"}
BEN = {"X-Forwarded-User": "ben"}
BUY = {"slot": "A", "side": "buy", "shares": 10}
FULL = {
    "game": 1,
    "next_game": 1,
    "over": None,
    "again": False,
    "hearts": 3,
    "rules": {"hearts": 3, "line": 950_000, "bots": [1, 2, 3, 4, 4]},
}
FIRST = FULL | {"next_step": 1, "finished_step": None}


@pytest.fixture
def client(games: Games, pool: ConnectionPool) -> Iterator[TestClient]:
    """Ana is the player, if a test doesn't say another one."""
    with TestClient(app_in_order(pool), headers=ANA) as client:
        yield client


def finish(client: TestClient, level: int) -> dict:
    client.post("/api/start", json={"step": level})
    for day in SKIPS:
        answer = client.post("/api/skip", json={"step": level, "day": day})
    return answer.json()


def test_a_new_player_can_start_level_1(client: TestClient) -> None:
    expected = {
        "today": None,
        "next_level": 1,
        "stocks": 15,
        "answers": 348,
        "bot_games": 12,
        "next_step": 1,
        "finished_step": None,
        "scores": None,
    } | FULL
    assert client.get("/api/state").json() == expected


def test_day_1(client: TestClient) -> None:
    answer = client.post("/api/start", json={"step": 1})
    assert answer.status_code == 200
    today = answer.json()["today"]
    assert (today["level"], today["day"], today["last_day"]) == (1, 1, 30)
    assert today["date"] == "2020-01-15"
    assert today["cash"] == today["total"] == 1_000_000
    assert (today["profit"], today["percent"]) == (0, 0)
    assert [stock["name"] for stock in today["stocks"]] == list(NAMES)
    assert today["race"] == [
        {"name": name, "total": 1_000_000, "place": 1}
        for name in ("You", "ChatGPT", "Claude", "Grok", "DeepSeek")
    ]
    assert client.get("/api/state").json() == answer.json()


def test_all_numbers_of_a_stock_are_right(client: TestClient) -> None:
    client.post("/api/start", json={"step": 1})
    client.post("/api/play", json={"step": 1, "day": 1, "orders": [BUY]})
    more = {"slot": "A", "side": "buy", "shares": 5}
    today = client.post("/api/play", json={"step": 1, "day": 2, "orders": [more]}).json()["today"]
    one, two, three = (cents(1, 0, day) for day in (1, 2, 3))
    paid = 10 * one + 5 * two
    stock = today["stocks"][0]
    assert stock["price"] == three
    assert stock["moved"] == three - two
    assert stock["change"] == pytest.approx((three - two) / two * 10_000, abs=0.51)
    assert (stock["shares"], stock["value"], stock["profit"]) == (15, 15 * three, 15 * three - paid)
    assert stock["average_paid"] == pytest.approx(paid / 15, abs=0.51)
    assert stock["clues"] == {
        "low": min(cents(1, 0, day) for day in range(-60, 4)),
        "high": max(cents(1, 0, day) for day in range(-60, 4)),
        "activity": 150,
        "risk": 210,
        "risk_word": "medium",
    }
    assert today["cash"] == 1_000_000 - paid
    assert today["total"] == today["cash"] + 15 * three
    assert today["profit"] == today["total"] - 1_000_000
    assert today["stocks"][1]["average_paid"] is None


def ask_history(client: TestClient, level: int, day: int, slot: str = "A") -> Response:
    return client.get("/api/history", params={"step": level, "day": day, "slot": slot})


def test_the_date_moves_with_every_day(client: TestClient) -> None:
    client.post("/api/start", json={"step": 1})
    after = client.post("/api/skip", json={"step": 1, "day": 1}).json()["today"]
    assert (after["day"], after["date"]) == (4, "2020-01-20")  # A weekend is between.


def test_the_history_has_every_price_up_to_today(client: TestClient) -> None:
    client.post("/api/start", json={"step": 1})
    client.post("/api/play", json={"step": 1, "day": 1, "orders": []})
    found = ask_history(client, 1, 2, "C").json()
    days = range(1 - HISTORY[1], 3)
    assert found["dates"] == [str(date_of(day)) for day in days]
    assert found["prices"] == [cents(1, 2, day) for day in days]
    assert len(found["volumes"]) == len(days)
    assert (found["step"], found["day"], found["slot"]) == (1, 2, "C")
    # Less than 5 years of prices, so there is no button for 5 years.
    assert [button["name"] for button in found["buttons"]] == ["1W", "1M", "3M", "1Y", "MAX"]
    week, *_, longest = found["buttons"]
    assert found["dates"][week["start"]] == str(date_of(-3))
    assert longest["start"] == 0
    old, now = found["prices"][0], found["prices"][-1]
    assert longest["change"] == pytest.approx((now - old) / old * 10_000, abs=0.51)


def test_a_long_history_has_a_button_for_5_years(client: TestClient) -> None:
    finish(client, 1)
    client.post("/api/start", json={"step": 2})
    found = ask_history(client, 2, 1).json()
    start = {button["name"]: found["dates"][button["start"]] for button in found["buttons"]}
    assert start["5Y"] == "2015-01-15"


@pytest.mark.parametrize(("level", "day"), [(1, 2), (1, 30), (2, 1)])
def test_the_history_of_another_day_or_level_is_refused(
    client: TestClient, level: int, day: int
) -> None:
    assert ask_history(client, 1, 1).status_code == 409  # Nothing has started.
    client.post("/api/start", json={"step": 1})
    answer = ask_history(client, level, day)
    assert answer.status_code == 409
    assert answer.json().keys() == {"detail"}
    assert ask_history(client, 1, 1, "F").status_code == 422
    finish(client, 1)
    assert ask_history(client, 1, 30).status_code == 409


def test_without_the_history_no_level_is_open(
    client: TestClient, market: psycopg.Connection
) -> None:
    market.execute("DELETE FROM market.history_of")
    assert client.get("/api/state").json()["next_level"] is None


def test_the_race_has_the_money_of_today_best_first(client: TestClient) -> None:
    client.post("/api/start", json={"step": 1})
    race = client.post("/api/skip", json={"step": 1, "day": 1}).json()["today"]["race"]
    expected = {"You": 1_000_000}
    for slot, name in enumerate(("ChatGPT", "Claude", "Grok", "DeepSeek")):
        expected[name] = 1_000_000 + 50 * (cents(1, slot, 4) - cents(1, slot, 1))
    assert {racer["name"]: racer["total"] for racer in race} == expected
    totals = [racer["total"] for racer in race]
    assert totals == sorted(totals, reverse=True)
    for racer in race:
        assert racer["place"] == 1 + sum(total > racer["total"] for total in totals)


def test_an_old_click_gets_the_real_state(client: TestClient) -> None:
    client.post("/api/start", json={"step": 1})
    click = {"step": 1, "day": 1, "orders": [BUY]}
    first = client.post("/api/play", json=click)
    again = client.post("/api/play", json=click)
    assert (first.status_code, again.status_code) == (200, 409)
    assert again.json() == first.json()


def test_wrong_orders_get_a_simple_message(client: TestClient) -> None:
    client.post("/api/start", json={"step": 1})
    click = {"step": 1, "day": 1, "orders": [{**BUY, "shares": 100_000}]}
    answer = client.post("/api/play", json=click)
    assert answer.status_code == 422
    assert answer.json() == {"message": "You don't have enough money for these orders."}


@pytest.mark.parametrize("path", ["play", "skip"])
@pytest.mark.parametrize("change", [{"day": 2}, {"day": 30}, {"step": 2}])
def test_a_future_day_or_level_is_refused(
    client: TestClient, path: str, change: dict[str, int]
) -> None:
    before = client.post("/api/start", json={"step": 1}).json()
    orders = {"orders": []} if path == "play" else {}
    answer = client.post(f"/api/{path}", json={"step": 1, "day": 1, **orders, **change})
    assert answer.status_code == 409
    assert answer.json() == before


def test_levels_open_one_after_the_other(client: TestClient) -> None:
    """Nothing is bought here. That beats at least 2 bots in both levels."""
    assert client.post("/api/start", json={"step": 2}).status_code == 409
    for step in (1, 2):
        scores = {"tries": step, "passed": step, "profit": 0}
        numbers = {"next_step": step + 1, "next_level": step + 1, "finished_step": step}
        ready = {"stocks": 15, "answers": 348, "bot_games": 12}  # 3 levels: 4 bots, 29 days
        end = {"today": None, "scores": scores} | numbers | ready | FULL
        assert finish(client, step) == end
        assert client.post("/api/start", json={"step": step + 2}).status_code == 409


def test_nothing_is_open_while_prices_and_ai_results_do_not_fit(
    client: TestClient, market: psycopg.Connection
) -> None:
    playing = client.post("/api/start", json={"step": 1}).json()
    add_prices(market, "prices-2", change=700)
    nothing = {
        "today": None,
        "next_level": None,
        "stocks": None,
        "answers": None,
        "bot_games": None,
        "next_step": 1,
        "finished_step": None,
        "scores": None,
    } | FULL
    assert client.get("/api/state", headers=BEN).json() == nothing
    assert client.get("/api/state").json() == playing  # A started level goes on.
    add_ai_results(market, "ai-2", change=700)
    assert client.get("/api/state", headers=BEN).json()["next_level"] == 1


def test_before_the_new_tables_are_there_no_level_is_open(
    client: TestClient, market: psycopg.Connection
) -> None:
    """The app can be online before the price job has run. That is no error, and nothing is lost."""
    playing = client.post("/api/start", json={"step": 1}).json()
    market.execute("DROP TABLE market.history_of")
    assert client.get("/api/state").json() == playing
    nothing = {
        "today": None,
        "next_level": None,
        "stocks": None,
        "answers": None,
        "bot_games": None,
        "next_step": 1,
        "finished_step": None,
        "scores": None,
    } | FULL
    assert client.get("/api/state", headers=BEN).json() == nothing
    assert client.post("/api/start", json={"step": 1}, headers=BEN).status_code == 422
    market.execute("DROP SCHEMA market CASCADE")
    assert client.get("/api/state", headers=BEN).json() == nothing


def test_nobody_can_play_as_another_player(client: TestClient) -> None:
    client.post("/api/start", json={"step": 1})
    assert client.get("/api/state?player=ana", headers=BEN).json()["today"] is None
    click = {"step": 1, "player": "ana"}
    assert client.post("/api/start", json=click, headers=BEN).status_code == 422


def test_without_a_login_nothing_works(client: TestClient) -> None:
    nobody = {"X-Forwarded-User": ""}
    assert client.get("/api/state", headers=nobody).status_code == 401
    assert client.get("/api/history", headers=nobody).status_code == 401
    for path in ("start", "play", "skip"):
        answer = client.post(f"/api/{path}", json={"step": 1, "day": 1}, headers=nobody)
        assert answer.status_code == 401


@pytest.mark.parametrize(
    ("site", "status"), [("same-origin", 200), ("cross-site", 403), ("none", 403)]
)
def test_another_website_can_not_click(client: TestClient, site: str, status: int) -> None:
    answer = client.post("/api/start", json={"step": 1}, headers={"Sec-Fetch-Site": site})
    assert answer.status_code == status


def test_only_json_is_accepted(client: TestClient) -> None:
    for kind in ("text/plain", "application/x-www-form-urlencoded"):
        answer = client.post("/api/start", content='{"step": 1}', headers={"Content-Type": kind})
        assert answer.status_code == 422
    assert client.get("/api/state").json()["today"] is None


@pytest.mark.parametrize(
    "order",
    [
        {**BUY, "slot": "F"},
        {**BUY, "side": "hold"},
        {**BUY, "shares": 0},
        {**BUY, "shares": -1},
        {**BUY, "shares": 1.5},
        {**BUY, "shares": "10"},
        {**BUY, "shares": True},
        {**BUY, "shares": 10**30},
        {**BUY, "price": 1},
        {},
    ],
)
def test_a_strange_order_saves_nothing(client: TestClient, order: dict) -> None:
    before = client.post("/api/start", json={"step": 1}).json()
    click = {"step": 1, "day": 1, "orders": [order]}
    assert client.post("/api/play", json=click).status_code == 422
    assert client.get("/api/state").json() == before
