"""Nobody can find the future in an answer. The whole future is changed after every day."""

import psycopg
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool

from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.web import create_app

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
    "UPDATE market.level_prices SET date = date + 400",
    "UPDATE market.levels SET stock = stock || 'X', name = name || ' X' WHERE level > 1",
]


def answers(pool: ConnectionPool, day: int) -> list[str]:
    """All that the server says on this day. A new server, so it remembers no prices."""
    clicks = [
        ("/api/start", {"level": 1}),
        ("/api/start", {"level": 2}),
        ("/api/play", {"level": 1, "day": day + 1, "orders": []}),
        ("/api/play", {"level": 1, "day": 30, "orders": []}),
        ("/api/skip", {"level": 2, "day": 1}),
        (
            "/api/play",
            {"level": 1, "day": day, "orders": [{"slot": "A", "side": "sell", "shares": 999}]},
        ),
    ]
    with TestClient(create_app(Progress(pool), pool), headers=PLAYER) as client:
        found = [client.get("/api/state").text]
        return found + [client.post(path, json=body).text for path, body in clicks]


def test_a_changed_future_changes_no_answer_of_today(
    games: Games, pool: ConnectionPool, market: psycopg.Connection
) -> None:
    order = {"slot": "B", "side": "buy", "shares": 20}
    with TestClient(create_app(Progress(pool), pool), headers=PLAYER) as client:
        client.post("/api/start", json={"level": 1})
    for day in range(1, 30):
        before = answers(pool, day)
        for change in CHANGE_THE_FUTURE:
            assert market.execute(change, {"day": day}).rowcount > 0
        assert answers(pool, day) == before, f"day {day} shows something of the future"
        for secret in ("prices-1", "ai-1", "2020-", "2021-", "MADE", "perfect", "date", "volume"):
            assert not any(secret in text for text in before)
        with TestClient(create_app(Progress(pool), pool), headers=PLAYER) as client:
            click = {"level": 1, "day": day, "orders": [order] if day == 1 else []}
            assert client.post("/api/play", json=click).status_code == 200


def test_the_chart_ends_today(games: Games, pool: ConnectionPool) -> None:
    with TestClient(create_app(Progress(pool), pool), headers=PLAYER) as client:
        now = client.post("/api/start", json={"level": 1}).json()["today"]
        while now is not None:
            for stock in now["stocks"]:
                assert len(stock["history"]) == 30 + now["day"]
                assert stock["history"][-1] == stock["price"]
            click = {"level": 1, "day": now["day"], "orders": []}
            now = client.post("/api/play", json=click).json()["today"]
