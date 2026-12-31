"""Nobody can find the future in an answer. The whole future is changed after every day."""

import psycopg
from clicks import app_in_order
from fastapi.testclient import TestClient
from made_up_market import date_of
from psycopg_pool import ConnectionPool

from stock_app.game import Games

PLAYER = {"X-Forwarded-User": "ana"}

# Every table with something that a player may not know on this day.
CHANGE_THE_FUTURE = [
    "UPDATE market.level_prices SET cents = cents + 137 + day * 3, volume = volume + 9"
    " WHERE level > 1 OR day > %(day)s",
    "UPDATE market.level_clues SET trend = trend + 999, low = low - 7, high = high + 5000,"
    " activity = NULL, risk = risk + 77, risk_word = 'high' WHERE level > 1 OR day > %(day)s",
    "UPDATE market.ai_days SET total = total + 4321, cash = 1, status = 'broken', problem = 'x'"
    " WHERE level > 1 OR day > %(day)s",
    "UPDATE market.ai_results SET total = total + 5555",
    "UPDATE market.perfect_answers SET total = total + 777",
    "UPDATE market.levels SET first_date = first_date + 400, last_date = last_date + 400",
    "UPDATE market.level_prices SET date = date + 400 WHERE level > 1 OR day > %(day)s",
    "UPDATE market.price_history SET cents = cents + 211, volume = volume + 13"
    " WHERE stock NOT LIKE 'MADE1%%' OR date > %(today)s",
    "DELETE FROM market.price_history WHERE date = %(today)s::date + 28",
    "UPDATE market.levels SET stock = stock || 'X', name = name || ' X' WHERE level > 1",
]

# The two price tables must fit together again before the next day is played.
SAVE_THE_PRICES = """
CREATE TEMP TABLE old_days AS TABLE market.level_prices;
CREATE TEMP TABLE old_history AS TABLE market.price_history;
"""
BRING_THEM_BACK = """
TRUNCATE market.level_prices, market.price_history;
INSERT INTO market.level_prices TABLE old_days;
INSERT INTO market.price_history TABLE old_history;
"""


def answers(pool: ConnectionPool, day: int) -> list[str]:
    """All that the server says on this day. A new server, so it remembers no prices."""
    clicks = [
        ("/api/start", {"step": 1}),
        ("/api/start", {"step": 2}),
        ("/api/play", {"step": 1, "day": day + 1, "orders": []}),
        ("/api/play", {"step": 1, "day": 30, "orders": []}),
        ("/api/skip", {"step": 2, "day": 1}),
        (
            "/api/play",
            {"step": 1, "day": day, "orders": [{"slot": "A", "side": "sell", "shares": 999}]},
        ),
    ]
    with TestClient(app_in_order(pool), headers=PLAYER) as client:
        paths = ("state", "scores", "result?step=1", "result?step=2")
        found = [client.get(f"/api/{path}").text for path in paths]
        for at in (day, day + 1, 30):
            for slot in "ABCDE":
                asked = {"step": 1, "day": at, "slot": slot}
                chart = client.get("/api/history", params=asked)
                assert chart.status_code == (200 if at == day else 409)
                found.append(chart.text)
        sent = [client.post(path, json=body) for path, body in clicks]
        assert "You can't sell more shares than you have." in sent[-1].text
        return found + [answer.text for answer in sent]


def test_a_changed_future_changes_no_answer_of_today(
    games: Games, pool: ConnectionPool, market: psycopg.Connection
) -> None:
    order = {"slot": "B", "side": "buy", "shares": 20}
    with TestClient(app_in_order(pool), headers=PLAYER) as client:
        client.post("/api/start", json={"step": 1})
    market.execute(SAVE_THE_PRICES)
    for day in range(1, 30):
        before = answers(pool, day)
        for change in CHANGE_THE_FUTURE:
            values = {"day": day, "today": date_of(day)}
            assert market.execute(change, values).rowcount > 0
        assert answers(pool, day) == before, f"day {day} shows something of the future"
        for secret in ("prices-1", "ai-1", "history of", "MADE", "perfect", str(date_of(day + 1))):
            assert not any(secret in text for text in before)
        market.execute(BRING_THEM_BACK)
        with TestClient(app_in_order(pool), headers=PLAYER) as client:
            click = {"step": 1, "day": day, "orders": [order] if day == 1 else []}
            assert client.post("/api/play", json=click).status_code == 200


def test_the_chart_ends_today(games: Games, pool: ConnectionPool) -> None:
    with TestClient(app_in_order(pool), headers=PLAYER) as client:
        now = client.post("/api/start", json={"step": 1}).json()["today"]
        while now is not None:
            for stock in now["stocks"]:
                asked = {"step": 1, "day": now["day"], "slot": stock["slot"]}
                chart = client.get("/api/history", params=asked).json()
                assert chart["dates"][-1] == now["date"]
                assert chart["prices"][-1] == stock["price"]
                assert chart["prices"][-1] - chart["prices"][-2] == stock["moved"]
            click = {"step": 1, "day": now["day"], "orders": []}
            now = client.post("/api/play", json=click).json()["today"]


def test_the_scores_show_nothing_of_the_level_that_is_open(
    games: Games, pool: ConnectionPool, market: psycopg.Connection
) -> None:
    """Level 1 is finished and level 2 is on day 6."""

    def seen() -> list[str]:
        with TestClient(app_in_order(pool), headers=PLAYER) as client:
            paths = ("scores", "result?step=1", "result?step=2", "result?step=3")
            return [client.get(f"/api/{path}").text for path in paths]

    with TestClient(app_in_order(pool), headers=PLAYER) as client:
        client.post("/api/start", json={"step": 1})
        for day in range(1, 30, 5):
            client.post("/api/skip", json={"step": 1, "day": day})
        client.post("/api/start", json={"step": 2})
        client.post("/api/skip", json={"step": 2, "day": 1})
    before = seen()
    for change in (
        "UPDATE market.level_prices SET cents = cents + 500, date = date + 9 WHERE level > 1",
        "UPDATE market.ai_days SET total = total + 9, status = 'broken' WHERE level > 1",
        "UPDATE market.ai_results SET total = total + 9 WHERE level > 1",
        "UPDATE market.perfect_answers SET total = total + 9 WHERE level > 1",
        "UPDATE market.levels SET name = 'X', stock = 'X' || slot, last_date = last_date + 9"
        " WHERE level > 1",
    ):
        assert market.execute(change).rowcount > 0
    assert seen() == before
