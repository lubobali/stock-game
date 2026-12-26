from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool

from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.web import create_app

ANA = {"X-Forwarded-User": "ana"}
BEN = {"X-Forwarded-User": "ben"}


@pytest.fixture
def client(progress: Progress, pool: ConnectionPool) -> Iterator[TestClient]:
    with TestClient(create_app(progress, pool, Games(pool))) as client:
        yield client


def test_the_page_opens(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert 'name="viewport"' in page.text


@pytest.mark.parametrize("name", ["style.css", "main.js", "flag.svg", "logo.webp", "icon.png"])
def test_the_page_has_its_files(client: TestClient, name: str) -> None:
    assert f"static/{name}" in client.get("/").text
    assert client.get(f"/static/{name}").status_code == 200


def test_a_new_game_is_on_day_1(client: TestClient) -> None:
    assert client.get("/api/game", headers=ANA).json() == {"day": 1, "last_day": 30}


def test_next_day(client: TestClient) -> None:
    answer = client.post("/api/next-day", json={"day": 1}, headers=ANA)
    assert answer.status_code == 200
    assert answer.json() == {"day": 2, "last_day": 30}
    assert client.get("/api/game", headers=ANA).json()["day"] == 2


def test_an_old_click_gets_the_real_day_back(client: TestClient) -> None:
    client.post("/api/next-day", json={"day": 1}, headers=ANA)
    answer = client.post("/api/next-day", json={"day": 1}, headers=ANA)
    assert answer.status_code == 409
    assert answer.json() == {"day": 2, "last_day": 30}


def test_my_clicks_do_not_change_your_game(client: TestClient) -> None:
    client.post("/api/next-day", json={"day": 1}, headers=ANA)
    assert client.get("/api/game", headers=BEN).json()["day"] == 1


@pytest.mark.parametrize("headers", [{}, {"X-Forwarded-User": ""}])
def test_without_a_player_nothing_works(client: TestClient, headers: dict[str, str]) -> None:
    assert client.get("/api/game", headers=headers).status_code == 401
    assert client.post("/api/next-day", json={"day": 1}, headers=headers).status_code == 401


def test_on_this_computer_there_is_one_player(progress: Progress, pool: ConnectionPool) -> None:
    with TestClient(create_app(progress, pool, Games(pool), local_player="me")) as client:
        client.post("/api/next-day", json={"day": 1})
        assert client.get("/api/game").json()["day"] == 2
    assert progress.day("me") == 2


@pytest.mark.parametrize("body", [{}, {"day": "1"}, {"day": 1.0}, {"day": True}, {"day": None}, []])
def test_a_wrong_request_changes_nothing(client: TestClient, body: object) -> None:
    assert client.post("/api/next-day", json=body, headers=ANA).status_code == 422
    assert client.get("/api/game", headers=ANA).json()["day"] == 1


def test_the_browser_always_asks_for_the_newest(client: TestClient) -> None:
    for path in ["/", "/static/main.js"]:
        assert client.get(path).headers["cache-control"] == "no-cache"


def test_a_private_answer_is_never_stored(client: TestClient) -> None:
    assert client.get("/api/game", headers=ANA).headers["cache-control"] == "no-store"


def test_the_page_can_load_only_our_own_files(client: TestClient) -> None:
    rules = client.get("/").headers["content-security-policy"]
    assert "default-src 'self'" in rules
    assert "frame-ancestors 'none'" in rules
