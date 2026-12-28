"""By rules 4 a wrong answer costs a life, but the level goes on. The last life ends the game."""

import json
from collections.abc import Callable, Iterator
from pathlib import Path

import psycopg
import pytest
from clicks import in_order
from copy_checks import BadCopyError, count_days
from copy_progress import copy_progress
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool
from stock_engine.play import Order
from test_danger_line import price
from test_game import rows
from test_hearts import bots
from test_joker import ANA, right, wrong

from stock_app.game import Games, MovedError
from stock_app.position import Position
from stock_app.progress import Progress
from stock_app.rules import DANGER_LINE
from stock_app.web import create_app

END = "SELECT level, passed, why FROM game.level_results ORDER BY finished_at"


@pytest.fixture
def plain(pool: ConnectionPool, games: Games) -> Games:
    """The real game. Nobody answers by himself here."""
    return Games(pool, in_order)


@pytest.fixture
def client(plain: Games, pool: ConnectionPool) -> Iterator[TestClient]:
    with TestClient(create_app(Progress(pool), pool, plain), headers=ANA) as client:
        yield client


def play(games: Games, step: int, bad: tuple[int, ...] = (), until: int = 30) -> Position:
    """Wrong answers on the `bad` days, right ones on the others. No trades."""
    now = games.start("ana", step)
    while not now.finished:
        if now.question:
            slot = wrong(now) if now.day in bad else right(now)
            now = games.answer("ana", step, now.day, slot)
        elif now.day >= until:
            return now
        else:
            now = games.skip("ana", step, now.day)
    return now


def test_after_a_wrong_answer_the_same_day_goes_on(
    plain: Games, client: TestClient, settings: dict[str, str]
) -> None:
    plain.start("ana", 1)
    plain.play("ana", 1, 1, [Order("A", "buy", 10)])
    now = plain.skip("ana", 1, 2)
    assert now.day == 4
    bad = wrong(now)
    after = plain.answer("ana", 1, 4, bad)
    assert (after.day, after.finished, after.question) == (4, False, None)
    assert after.portfolio == now.portfolio
    assert rows(settings, END) == []
    state = client.get("/api/state").json()
    assert (state["hearts"], state["finished_step"], state["over"]) == (2, None, None)
    assert state["today"]["missed"]["given"] == bad
    assert state["today"]["missed"]["answer"] == right(now)
    assert state["today"]["solved"] is None
    assert client.get("/api/state").json() == state  # Also after a reload
    with pytest.raises(MovedError):
        plain.answer("ana", 1, 4, right(now))  # No second try
    assert plain.play("ana", 1, 4, [Order("A", "sell", 10)]).day == 5
    state = client.get("/api/state").json()
    assert (state["hearts"], state["today"]["missed"]) == (2, None)


def test_nothing_is_told_before_the_answer(plain: Games, client: TestClient) -> None:
    plain.start("ana", 1)
    assert plain.skip("ana", 1, 1).question
    waits = client.get("/api/state")
    assert waits.json()["today"]["question"]
    assert waits.json()["today"]["missed"] is None
    assert '"answer"' not in waits.text


def test_after_a_right_answer_nothing_was_missed(plain: Games, client: TestClient) -> None:
    plain.start("ana", 1)
    plain.answer("ana", 1, 4, right(plain.skip("ana", 1, 1)))
    state = client.get("/api/state").json()
    assert (state["hearts"], state["today"]["missed"]) == (3, None)


def test_a_level_can_be_passed_with_lost_lives(
    plain: Games, client: TestClient, market: psycopg.Connection, settings: dict[str, str]
) -> None:
    bots(market, *[900_000] * 4)
    assert play(plain, 1, bad=(4, 21)).day == 30
    assert rows(settings, END) == [(1, True, None)]
    state = client.get("/api/state").json()
    assert (state["hearts"], state["next_level"], state["again"]) == (1, 2, False)
    result = client.get("/api/result?step=1").json()
    assert (result["hearts"], result["passed"], result["question"]) == (1, True, None)
    assert client.post("/api/coach", json={"step": 1}).status_code == 404
    assert plain.start("ana", 2).hearts == 1
    assert client.get("/api/state").json()["hearts"] == 1


def test_the_third_wrong_answer_ends_the_game(
    plain: Games, client: TestClient, settings: dict[str, str]
) -> None:
    now = play(plain, 1, bad=(4, 11, 21))
    assert (now.day, now.finished, now.stopped) == (21, True, False)
    assert rows(settings, END) == [(1, False, "question")]
    state = client.get("/api/state").json()
    assert (state["hearts"], state["over"], state["next_game"]) == (0, "lost", 2)
    assert plain.start("ana", 1, game=2).hearts == 3
    result = client.get("/api/result?step=1").json()
    assert (result["hearts"], result["why"], result["day"]) == (0, "question", 21)
    assert result["question"]["answer"] != result["question"]["given"]
    assert client.post("/api/coach", json={"step": 1}).status_code == 200


def test_lives_of_an_earlier_level_count(
    plain: Games, client: TestClient, market: psycopg.Connection, settings: dict[str, str]
) -> None:
    """One life lost by an answer, one by the bots. The next wrong answer is the last one."""
    bots(market, *[1_100_000] * 4)
    play(plain, 1, bad=(11,))
    state = client.get("/api/state").json()
    assert (state["hearts"], state["again"], state["next_level"]) == (1, True, 1)
    now = play(plain, 2, bad=(4,))
    assert (now.day, now.finished) == (4, True)
    assert rows(settings, END) == [(1, False, "bots"), (2, False, "question")]
    assert client.get("/api/state").json()["over"] == "lost"


def test_the_last_life_can_go_by_the_bots(
    plain: Games, client: TestClient, market: psycopg.Connection
) -> None:
    bots(market, *[1_100_000] * 4)
    play(plain, 1, bad=(4, 11))
    state = client.get("/api/state").json()
    assert (state["hearts"], state["over"]) == (0, "lost")


def test_the_danger_line_after_a_wrong_answer(
    plain: Games, client: TestClient, market: psycopg.Connection, settings: dict[str, str]
) -> None:
    """Two things happened, so two lives are lost, and the reason is the last one."""
    price(market, 1, 1_000_000)
    price(market, 5, DANGER_LINE - 1)
    plain.start("ana", 1)
    plain.play("ana", 1, 1, [Order("A", "buy", 1)])
    now = plain.skip("ana", 1, 2)
    plain.answer("ana", 1, 4, wrong(now))
    assert plain.play("ana", 1, 4, []).finished
    assert rows(settings, END) == [(1, False, "danger")]
    assert client.get("/api/state").json()["hearts"] == 1
    assert client.get("/api/result?step=1").json()["question"] is None


def test_a_new_game_has_all_lives_again(plain: Games, client: TestClient) -> None:
    play(plain, 1, bad=(4, 11, 21))
    plain.start("ana", 1, game=2)
    assert client.get("/api/state").json()["hearts"] == 3


def test_a_game_of_the_older_rules_keeps_them(
    pool: ConnectionPool, plain: Games, client: TestClient, settings: dict[str, str]
) -> None:
    older = Games(pool, in_order, rules=3)
    older.start("ana", 1)
    now = plain.skip("ana", 1, 1)
    assert plain.answer("ana", 1, 4, wrong(now)).finished
    assert rows(settings, END) == [(1, False, "question")]
    assert client.get("/api/state").json()["hearts"] == 2
    assert plain.start("ana", 2).rules == 3


@pytest.mark.parametrize("bad", [(), (4,), (4, 21), (4, 11, 21)])
def test_the_backup_takes_these_games(
    plain: Games, market: psycopg.Connection, tmp_path: Path, bad: tuple[int, ...]
) -> None:
    play(plain, 1, bad=bad)
    assert copy_progress(market, tmp_path).exists()


def went_on_without_a_life(tables: dict) -> None:
    """The answer of day 11 was the third wrong one, but the level has more days."""
    for question in tables["questions"]:
        question["given"] = wrong_slot(question)
    tables["questions"][-1]["given"] = tables["questions"][-1]["answer"]
    tables["level_results"][0].update(why="question", passed=False)


def lost_by_a_question_with_lives_left(tables: dict) -> None:
    tables["level_results"][0].update(why="question", passed=False)


def passed_without_a_life(tables: dict) -> None:
    for question in tables["questions"]:
        question["given"] = wrong_slot(question)


def wrong_slot(question: dict) -> str:
    return "A" if question["answer"] != "A" else "B"


@pytest.mark.parametrize(
    "break_it",
    [went_on_without_a_life, lost_by_a_question_with_lives_left, passed_without_a_life],
)
def test_the_backup_refuses_impossible_lives(
    plain: Games,
    market: psycopg.Connection,
    tmp_path: Path,
    break_it: Callable[[dict], None],
) -> None:
    bots(market, *[900_000] * 4)
    play(plain, 1, bad=(4,))
    copy = copy_progress(market, tmp_path)
    tables = json.loads(copy.read_text())
    assert count_days(tables) == 29
    break_it(tables)
    with pytest.raises(BadCopyError):
        count_days(tables)


def test_the_backup_refuses_a_level_after_the_last_life(
    plain: Games, market: psycopg.Connection, tmp_path: Path
) -> None:
    bots(market, *[1_100_000] * 4)
    play(plain, 1, bad=(4,))
    play(plain, 2, until=1)
    tables = json.loads(copy_progress(market, tmp_path).read_text())
    for question in tables["questions"]:
        if question["level"] == 1 and question["day"] == 11:
            question["given"] = wrong_slot(question)
    with pytest.raises(BadCopyError, match="without a life"):
        count_days(tables)
