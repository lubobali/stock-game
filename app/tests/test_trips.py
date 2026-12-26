"""A click must not travel to the database many times: the player waits for every trip."""

from time import monotonic

import pytest
from fastapi.testclient import TestClient
from slow_road import slow_road

from stock_app.database import open_pool
from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.web import create_app

pytestmark = pytest.mark.cash_is_fine

PLAYER = {"X-Forwarded-User": "ana"}
TRIP = 0.3  # So long that the work of a busy computer doesn't count.
BUY = [{"slot": "A", "side": "buy", "shares": 1}]


def test_a_click_makes_few_trips(settings: dict[str, str], games: Games) -> None:
    trips = {}
    with (
        slow_road(settings, TRIP) as far,
        open_pool(far) as pool,
        TestClient(create_app(Progress(pool), pool, first_buy=0), headers=PLAYER) as client,
    ):
        assert client.post("/api/start", json={"level": 1}).status_code == 200
        for name, method, path, body in (
            ("play", "POST", "/api/play", {"level": 1, "day": 1, "orders": BUY}),
            ("skip", "POST", "/api/skip", {"level": 1, "day": 2}),
            ("state", "GET", "/api/state", None),
        ):
            start = monotonic()
            assert client.request(method, path, json=body).status_code == 200
            trips[name] = int((monotonic() - start) / TRIP)
    assert trips["play"] <= 8, trips
    assert trips["skip"] <= 8, trips
    assert trips["state"] <= 5, trips
