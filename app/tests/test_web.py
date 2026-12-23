from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from stock_app.web import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as client:
        yield client


def test_the_page_opens(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert 'name="viewport"' in page.text


@pytest.mark.parametrize("name", ["style.css", "page.js", "logo.webp", "icon.png"])
def test_the_page_has_its_files(client: TestClient, name: str) -> None:
    assert f"static/{name}" in client.get("/").text
    assert client.get(f"/static/{name}").status_code == 200


def test_a_new_game_is_on_day_1(client: TestClient) -> None:
    assert client.get("/api/game").json() == {"day": 1, "last_day": 30}


def test_next_day(client: TestClient) -> None:
    answer = client.post("/api/next-day", json={"day": 1})
    assert answer.status_code == 200
    assert answer.json() == {"day": 2, "last_day": 30}
    assert client.get("/api/game").json()["day"] == 2


def test_an_old_click_gets_the_real_day_back(client: TestClient) -> None:
    client.post("/api/next-day", json={"day": 1})
    answer = client.post("/api/next-day", json={"day": 1})
    assert answer.status_code == 409
    assert answer.json() == {"day": 2, "last_day": 30}


def test_many_clicks_at_once_count_once(client: TestClient) -> None:
    with ThreadPoolExecutor(8) as pool:
        answers = pool.map(lambda _: client.post("/api/next-day", json={"day": 1}), range(16))
        codes = sorted(answer.status_code for answer in answers)
    assert codes == [200] + [409] * 15
    assert client.get("/api/game").json()["day"] == 2


@pytest.mark.parametrize("body", [{}, {"day": "1"}, {"day": 1.0}, {"day": True}, {"day": None}, []])
def test_a_wrong_request_changes_nothing(client: TestClient, body: object) -> None:
    assert client.post("/api/next-day", json=body).status_code == 422
    assert client.get("/api/game").json()["day"] == 1


def test_two_apps_do_not_share_a_game(client: TestClient) -> None:
    client.post("/api/next-day", json={"day": 1})
    with TestClient(create_app()) as other:
        assert other.get("/api/game").json()["day"] == 1


def test_the_browser_always_asks_for_the_newest(client: TestClient) -> None:
    for path in ["/", "/api/game", "/static/page.js"]:
        assert client.get(path).headers["cache-control"] == "no-cache"
