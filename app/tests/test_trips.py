"""A click must not travel to the database many times: the player waits for every trip."""

from time import monotonic

from clicks import in_order
from fastapi.testclient import TestClient
from slow_road import slow_road

from stock_app.database import open_pool
from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.web import create_app

PLAYER = {"X-Forwarded-User": "ana"}
TRIP = 0.3  # So long that the work of a busy computer doesn't count.
BUY = [{"slot": "A", "side": "buy", "shares": 1}]


def test_a_click_makes_few_trips(settings: dict[str, str], games: Games) -> None:
    trips = {}
    with (
        slow_road(settings, TRIP) as far,
        open_pool(far) as pool,
        TestClient(
            create_app(Progress(pool), pool, Games(pool, in_order)), headers=PLAYER
        ) as client,
    ):
        assert client.post("/api/start", json={"step": 1}).status_code == 200
        for name, method, path, body in (
            ("play", "POST", "/api/play", {"step": 1, "day": 1, "orders": BUY}),
            ("question", "POST", "/api/skip", {"step": 1, "day": 2}),  # On day 4 the Joker asks.
            ("answer", "POST", "/api/answer", None),
            ("skip", "POST", "/api/skip", {"step": 1, "day": 4}),
            ("state", "GET", "/api/state", None),
        ):
            if name == "answer":
                now = games.position("ana")
                assert now
                assert now.question
                body = {"step": 1, "day": 4, "slot": now.question.answer}
            start = monotonic()
            assert client.request(method, path, json=body).status_code == 200
            trips[name] = int((monotonic() - start) / TRIP)
    assert trips["play"] <= 8, trips
    assert trips["skip"] <= 8, trips
    assert trips["question"] <= 12, trips
    assert trips["answer"] <= 8, trips
    assert trips["state"] <= 5, trips
