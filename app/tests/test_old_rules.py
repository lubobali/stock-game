"""Games from before the Joker stay as they are. They are not judged again and block nothing."""

from collections.abc import Iterator

import psycopg
import pytest
from clicks import KnowsAll
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool

from stock_app.game import Games, MovedError
from stock_app.progress import Progress
from stock_app.web import create_app

pytestmark = pytest.mark.cash_is_fine
ANA = {"X-Forwarded-User": "ana"}


@pytest.fixture
def old(games: Games, market: psycopg.Connection) -> psycopg.Connection:
    """Two finished levels, and level 3 is on day 6."""
    for level in (1, 2, 3):
        now = games.start("ana", level)
        while not now.finished and (level, now.day) != (3, 6):
            now = games.skip("ana", level, now.day)
    market.execute("DELETE FROM game.questions")
    market.execute("UPDATE game.level_starts SET rules = 1")
    market.execute("UPDATE game.level_results SET passed = NULL, why = NULL")
    return market


@pytest.fixture
def client(old: psycopg.Connection, games: Games, pool: ConnectionPool) -> Iterator[TestClient]:
    with TestClient(create_app(Progress(pool), pool, games), headers=ANA) as client:
        yield client


def test_an_old_open_level_does_not_block_a_new_game(client: TestClient, games: Games) -> None:
    state = client.get("/api/state").json()
    assert (state["today"], state["over"]) == (None, "old")
    assert (state["next_game"], state["next_level"], state["hearts"]) == (2, 1, 3)
    assert state["finished_level"] is None  # Level 3 was never finished.
    for click in (lambda: games.skip("ana", 3, 6), lambda: games.play("ana", 3, 6, [])):
        with pytest.raises(MovedError):
            click()
    with pytest.raises(MovedError):
        games.start("ana", 4)
    new = games.start("ana", 1, 2)
    assert (new.game, new.step, new.day) == (2, 1, 1)
    state = client.get("/api/state").json()
    assert (state["over"], state["hearts"], state["today"]["day"]) == (None, 3, 1)


def test_the_only_level_is_an_old_open_one(
    client: TestClient, old: psycopg.Connection, games: Games
) -> None:
    old.execute("DELETE FROM game.days WHERE level > 1")
    old.execute("DELETE FROM game.level_results")
    old.execute("DELETE FROM game.level_starts WHERE level > 1")
    old.execute("DELETE FROM game.days WHERE day > 7")
    state = client.get("/api/state").json()
    assert (state["over"], state["next_game"], state["next_level"]) == ("old", 2, 1)
    assert games.start("ana", 1, 2).game == 2


def test_an_old_finished_game_does_not_block_a_new_one(
    client: TestClient, old: psycopg.Connection, games: Games
) -> None:
    old.execute("DELETE FROM game.days WHERE level = 3")
    old.execute("DELETE FROM game.level_starts WHERE level = 3")
    assert client.get("/api/state").json()["over"] == "old"
    assert games.start("ana", 1, 2).game == 2


def test_old_results_can_be_read_and_have_no_verdict(client: TestClient) -> None:
    result = client.get("/api/result?level=1").json()
    assert (result["kept"], result["why"], result["question"]) == (None, None, None)
    assert (result["total"], result["day"]) == (1_000_000, 30)
    scores = client.get("/api/scores").json()
    assert [one["level"] for one in scores["levels"]] == [1, 2]
    assert scores["playing"] is None
    assert [(one["game"], one["kept"], one["over"]) for one in scores["games"]] == [(1, 0, "old")]
    assert client.get("/api/history?level=3&day=6&slot=A").status_code == 409


def test_a_level_that_fell_below_the_line_long_ago(
    client: TestClient, old: psycopg.Connection
) -> None:
    old.execute("DELETE FROM game.days WHERE level = 2 AND day > 4")
    old.execute("UPDATE game.level_results SET total = 940000 WHERE level = 2")
    result = client.get("/api/result?level=2").json()
    assert (result["stopped"], result["day"], result["kept"]) == (True, 5, None)


def test_the_helper_did_not_answer_old_levels(client: TestClient, games: Games) -> None:
    assert isinstance(games, KnowsAll)
    now = games.position("ana")
    assert now
    assert (now.asked, now.old) == ((), True)
