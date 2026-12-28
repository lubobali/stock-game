"""The Joker asks on day 1, 11 and 21. Before the answer nothing goes on, a wrong one ends it."""

from collections.abc import Iterator

import psycopg
import pytest
from clicks import KnowsAll, in_order
from copy_progress import copy_progress
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool
from solver import solve
from stock_engine.play import Order
from test_danger_line import ALL_IN, price
from test_game import at_the_same_time, rows
from test_hearts import bots

from stock_app.facts import read_facts
from stock_app.game import Games, MovedError
from stock_app.position import Position
from stock_app.progress import Progress
from stock_app.question import Clue, answer_of
from stock_app.rules import DANGER_LINE
from stock_app.web import create_app

ANA = {"X-Forwarded-User": "ana"}
END = "SELECT level, total, passed, why FROM game.level_results ORDER BY finished_at"
ASKED = "SELECT level, day, given = answer FROM game.questions ORDER BY asked_at"


@pytest.fixture
def plain(pool: ConnectionPool, games: Games) -> Games:
    """The real game. Nobody answers by himself here."""
    return Games(pool, in_order, rules=2)


@pytest.fixture
def client(plain: Games, pool: ConnectionPool) -> Iterator[TestClient]:
    with TestClient(create_app(Progress(pool), pool, plain), headers=ANA) as client:
        yield client


def right(now: Position) -> str:
    assert now.question
    return now.question.answer


def wrong(now: Position) -> str:
    return next(slot for slot in "ABCDE" if slot != right(now))


def to_day(games: Games, day: int, player: str = "ana") -> Position:
    """Answers everything right, but not the question of the last day."""
    now = games.start(player, 1)
    while now.day < day:
        now = games.answer(player, 1, now.day, right(now)) if now.question else now
        now = games.skip(player, 1, now.day)
    return now


@pytest.mark.parametrize("day", [1, 11, 21])
def test_before_the_answer_nothing_goes_on(plain: Games, day: int) -> None:
    now = to_day(plain, day)
    assert now.day == day
    assert now.question
    for click in (
        lambda: plain.play("ana", 1, day, []),
        lambda: plain.play("ana", 1, day, [Order("A", "buy", 1)]),
        lambda: plain.skip("ana", 1, day),
    ):
        with pytest.raises(MovedError):
            click()
    assert plain.position("ana") == now
    after = plain.answer("ana", 1, day, right(now))
    assert (after.day, after.question, after.finished) == (day, None, False)
    assert plain.play("ana", 1, day, []).day == day + 1


def test_the_question_fits_the_numbers_of_the_day(
    plain: Games, market: psycopg.Connection, settings: dict[str, str]
) -> None:
    kinds = []
    for day in (1, 11, 21):
        now = to_day(plain, day, f"player {day}")
        assert now.question
        kinds.append(now.question.kind)
        facts = read_facts(market, "prices-1", 1, day)
        assert answer_of(now.question.clues, facts) == now.question.answer
    assert kinds == ["risk", "detective", "detective"]  # Without own stocks
    assert rows(settings, "SELECT DISTINCT day FROM game.questions ORDER BY day") == [
        *[(1,), (11,), (21,)]
    ]


def test_on_day_21_it_asks_about_my_stocks(plain: Games, client: TestClient) -> None:
    now = plain.start("ana", 1)
    plain.answer("ana", 1, 1, right(now))
    buy = [Order("A", "buy", 20), Order("B", "buy", 1), Order("D", "buy", 40)]
    now = plain.play("ana", 1, 1, buy)
    while now.day < 21:
        now = plain.answer("ana", 1, now.day, right(now)) if now.question else now
        now = plain.skip("ana", 1, now.day)
    assert now.question
    assert now.question.kind == "portfolio"
    moved = [now.round.prices_on(21)[slot] - now.round.prices_on(20)[slot] for slot in "ABD"]
    money = dict(zip("ABD", (20 * moved[0], moved[1], 40 * moved[2]), strict=True))
    look = now.question.clues[0].look
    assert now.question.answer == (max if look == "highest" else min)(money, key=money.__getitem__)
    shown = client.get("/api/state").json()["today"]["question"]
    assert shown["numbers"] == {slot: [money.get(slot)] for slot in "ABCDE"}


def test_a_wrong_answer_ends_the_level_and_costs_one_heart(
    plain: Games, client: TestClient, settings: dict[str, str]
) -> None:
    now = to_day(plain, 11)
    after = plain.answer("ana", 1, 11, wrong(now))
    assert (after.day, after.finished, after.stopped, after.question) == (11, True, False, None)
    assert rows(settings, END) == [(1, 1_000_000, False, "question")]
    state = client.get("/api/state").json()
    assert (state["hearts"], state["today"], state["finished_step"]) == (2, None, 1)
    assert client.get("/api/state").json() == state  # Also after a reload
    result = client.get("/api/result?step=1").json()
    assert (result["why"], result["passed"], result["day"]) == ("question", False, 11)
    assert result["stopped"] is True
    assert result["question"]["answer"] == right(now)
    assert result["question"]["given"] == wrong(now)
    assert plain.start("ana", 2).day == 1


def test_a_wrong_answer_on_day_1_ends_it_before_any_trade(plain: Games, client: TestClient) -> None:
    now = plain.start("ana", 1)
    assert plain.answer("ana", 1, 1, wrong(now)).finished
    result = client.get("/api/result?step=1").json()
    assert (result["day"], result["total"], result["place"]) == (1, 1_000_000, 1)
    assert client.get("/api/scores").json()["levels"][0]["profit"] == 0


def test_the_answer_stays_on_the_server_until_the_player_has_answered(client: TestClient) -> None:
    """The question has the same fields, whatever the right answer is."""
    first = client.post("/api/start", json={"step": 1})
    question = first.json()["today"]["question"]
    assert question.keys() == {"kind", "clues", "numbers"}
    assert client.get("/api/result?step=1").status_code == 404
    click = {"step": 1, "day": 1, "orders": []}
    refused = client.post("/api/play", json=click)
    assert refused.status_code == 409
    assert refused.json() == first.json()
    for text in (first.text, refused.text, client.get("/api/scores").text):
        assert '"answer"' not in text


def test_the_numbers_are_the_ones_of_the_question(
    client: TestClient, market: psycopg.Connection
) -> None:
    question = client.post("/api/start", json={"step": 1}).json()["today"]["question"]
    facts = read_facts(market, "prices-1", 1, 1)
    clues = [Clue(clue["number"], clue["look"]) for clue in question["clues"]]
    assert question["numbers"] == {
        slot: [getattr(facts[slot], clue.number) for clue in clues] for slot in "ABCDE"
    }
    answer = answer_of(tuple(clues), facts)
    after = client.post("/api/answer", json={"step": 1, "day": 1, "slot": answer})
    assert after.status_code == 200
    assert after.json()["today"]["question"] is None
    assert after.json()["hearts"] == 3


def test_the_page_gets_enough_to_find_the_answer(plain: Games, client: TestClient) -> None:
    """A player who sees only the question and its numbers never loses a heart by it."""
    for level in (1, 2, 3):
        state = client.post("/api/start", json={"step": level}).json()
        while today := state["today"]:
            click = {"step": level, "day": today["day"]}
            if question := today["question"]:
                state = client.post("/api/answer", json=click | {"slot": solve(question)}).json()
                assert state["today"], question
            state = client.post("/api/skip", json=click).json()
        result = client.get(f"/api/result?step={level}").json()
        assert (result["day"], result["question"]) == (30, None)


def test_the_same_question_after_a_reload(plain: Games, pool: ConnectionPool) -> None:
    now = plain.start("ana", 1)
    assert Games(pool).position("ana") == now
    assert plain.start("ana", 1) == now


def test_an_answer_counts_once(plain: Games, settings: dict[str, str]) -> None:
    """The answer of the server got lost: the player taps again, also something else."""
    now = plain.start("ana", 1)
    plain.answer("ana", 1, 1, right(now))
    for slot in "ABCDE":
        with pytest.raises(MovedError):
            plain.answer("ana", 1, 1, slot)
    assert rows(settings, ASKED) == [(1, 1, True)]
    assert rows(settings, END) == []


def test_answers_at_the_same_moment(plain: Games, settings: dict[str, str]) -> None:
    for number in range(10):
        player = f"player {number}"
        now = plain.start(player, 1)
        answers = at_the_same_time(
            *[lambda player=player, slot=slot: plain.answer(player, 1, 1, slot) for slot in "ABCDE"]
        )
        assert sum(isinstance(answer, MovedError) for answer in answers) == 4
        after = plain.position(player)
        assert after
        [asked] = after.asked
        assert after.finished == (asked.given != right(now))
    lost = rows(settings, "SELECT count(*) FROM game.level_results WHERE why = 'question'")
    assert lost == rows(settings, "SELECT count(*) FROM game.questions WHERE given <> answer")


def test_a_click_from_a_lost_level_changes_nothing_in_the_next_one(plain: Games) -> None:
    now = plain.start("ana", 1)
    plain.answer("ana", 1, 1, wrong(now))
    new = plain.start("ana", 2)
    for click in (
        lambda: plain.answer("ana", 1, 1, right(new)),
        lambda: plain.play("ana", 1, 1, []),
        lambda: plain.skip("ana", 1, 1),
    ):
        with pytest.raises(MovedError):
            click()
    assert plain.position("ana") == new


@pytest.mark.parametrize(("level", "day"), [(1, 2), (2, 1), (1, 11)])
def test_only_the_open_question_can_be_answered(plain: Games, level: int, day: int) -> None:
    now = plain.start("ana", 1)
    with pytest.raises(MovedError):
        plain.answer("ana", level, day, right(now))
    assert plain.position("ana") == now


@pytest.mark.parametrize("body", [{"slot": "F"}, {"slot": 1}, {}, {"slot": "A", "right": True}])
def test_a_strange_answer_is_refused(client: TestClient, body: dict) -> None:
    before = client.post("/api/start", json={"step": 1}).json()
    answer = client.post("/api/answer", json={"step": 1, "day": 1} | body)
    assert answer.status_code == 422
    assert client.get("/api/state").json() == before


@pytest.mark.parametrize(("start", "stop"), [(7, 11), (10, 11), (17, 21), (22, 27), (27, 30)])
def test_a_skip_stops_where_the_joker_waits(plain: Games, start: int, stop: int) -> None:
    now = plain.start("ana", 1)
    while now.day < start:
        now = plain.answer("ana", 1, now.day, right(now)) if now.question else now
        now = plain.play("ana", 1, now.day, [])
    assert plain.skip("ana", 1, start).day == stop


def test_the_danger_line_comes_before_the_question(
    plain: Games, market: psycopg.Connection, settings: dict[str, str]
) -> None:
    price(market, 1, 1_000_000)
    price(market, 11, DANGER_LINE - 1)
    now = plain.start("ana", 1)
    plain.answer("ana", 1, 1, right(now))
    plain.play("ana", 1, 1, ALL_IN)
    plain.skip("ana", 1, 2)
    after = plain.skip("ana", 1, 7)
    assert (after.day, after.stopped, after.question) == (11, True, None)
    assert rows(settings, END) == [(1, DANGER_LINE - 1, False, "danger")]
    assert len(rows(settings, ASKED)) == 1


def test_a_fall_on_the_last_day_is_the_danger_line_too(
    games: Games, market: psycopg.Connection, settings: dict[str, str]
) -> None:
    """More money than all bots, but below the line. One event, one heart."""
    price(market, 1, 1_000_000)
    price(market, 30, DANGER_LINE - 1)
    bots(market, 1, 1, 1, 1)
    now = games.start("ana", 1)
    now = games.play("ana", 1, 1, ALL_IN)
    while not now.finished:
        now = games.skip("ana", 1, now.day)
    assert rows(settings, END) == [(1, DANGER_LINE - 1, False, "danger")]


def test_the_verdict_is_saved_once_and_never_counted_again(
    games: Games, market: psycopg.Connection, client: TestClient, settings: dict[str, str]
) -> None:
    now = games.start("ana", 1)
    while not now.finished:
        now = games.skip("ana", 1, now.day)
    assert rows(settings, END) == [(1, 1_000_000, True, None)]
    bots(market, *[2_000_000] * 4)
    assert client.get("/api/state").json()["hearts"] == 3
    assert client.get("/api/result?step=1").json()["passed"] is True


def test_the_questions_of_a_game_change(
    games: Games, market: psycopg.Connection, settings: dict[str, str]
) -> None:
    """With 6 possible questions about risk, three levels have three different ones."""
    market.execute("UPDATE market.level_clues SET risk = 90 + 20 * ascii(slot), activity = risk")
    older = KnowsAll(games._pool, in_order, rules=2)
    for level in (1, 2, 3):
        now = older.start("ana", level)
        while not now.finished:
            now = older.skip("ana", level, now.day)
    for day, different in ((1, 3), (11, 3), (21, 3)):
        found = rows(settings, f"SELECT DISTINCT clues FROM game.questions WHERE day = {day}")
        assert len(found) == different


def test_a_real_game_has_a_good_backup(plain: Games, pool: ConnectionPool, tmp_path: str) -> None:
    games = KnowsAll(pool, in_order, rules=3)
    now = games.start("ana", 1)
    while not now.finished:
        now = games.skip("ana", 1, now.day)
    plain.start("ana", 2)
    plain.answer("ana", 2, 4, wrong(plain.skip("ana", 2, 1)))
    plain.start("ana", 3)
    with pool.connection() as connection:
        assert copy_progress(connection, tmp_path).exists()


def test_the_helper_of_the_tests_answers_with_the_real_game(games: Games) -> None:
    assert isinstance(games, KnowsAll)
    assert games.start("ana", 1).question is None
