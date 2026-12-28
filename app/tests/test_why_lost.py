"""The teacher in the real game: asked once, saved with its keys, and read again by our check."""

from collections.abc import Callable

import psycopg
import pytest
from clicks import in_order
from fastapi.testclient import TestClient
from play_card_case import CardCase, ask_case, read_card_cases
from psycopg_pool import ConnectionPool
from test_teacher import MadeUpAi

from stock_app.ai import Ai
from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.web import create_app
from stock_app.why_parts import WhyWrong
from stock_app.why_wrong import read_why_wrong

# The made-up market has no numbers for the other kinds. test_why_wrong.py does them by hand.
PLAYED = [case for case in read_card_cases() if case.kind not in ("uptrend", "weekly return")]
BOUNCE = next(case for case in read_card_cases() if case.kind == "bounce")


@pytest.fixture
def games(pool: ConnectionPool, market: psycopg.Connection) -> Games:
    games = Games(pool, in_order, rules=3)  # A wrong answer ends the level.
    games.create_tables()
    return games


@pytest.fixture
def why(games: Games, market: psycopg.Connection) -> WhyWrong:
    ask_case(games, market, BOUNCE, "me")
    return read_why_wrong(market, games.answer("me", 1, BOUNCE.day, BOUNCE.given))


@pytest.fixture
def ask(pool: ConnectionPool, games: Games) -> Callable[[Ai | None], dict]:
    def answer(ai: Ai | None) -> dict:
        page = TestClient(create_app(Progress(pool), pool, games, "me", ai))
        return page.post("/api/coach", json={"step": 1}).json()

    return answer


def good(why: WhyWrong) -> str:
    return f"Nice try! {why.own}"


def ours(why: WhyWrong) -> dict:
    return {"text": why.text, "ai": False, "steps": [], "tip": why.tip}


def test_the_ai_is_asked_once(
    why: WhyWrong, ask: Callable[[Ai | None], dict], market: psycopg.Connection
) -> None:
    ai = MadeUpAi(good(why))
    for _ in range(3):
        shown = {"text": f"Nice try! {why.text}", "ai": True, "steps": [], "tip": why.tip}
        assert ask(ai) == shown
    assert len(ai.asked) == 1
    saved = market.execute("SELECT answer, problem, steps FROM game.ai_texts").fetchall()
    assert saved == [(good(why), None, ["teacher"])]


@pytest.mark.parametrize("answers", [(None,), ("Buy Ford!", "Buy Nike!")])
def test_without_a_good_text_ours_comes(
    why: WhyWrong, ask: Callable[[Ai | None], dict], answers: tuple
) -> None:
    ai = MadeUpAi(*answers)
    assert ask(ai) == ours(why)
    assert ask(ai) == ours(why)
    assert len(ai.asked) == len(answers)


def test_without_an_ai_ours_comes(why: WhyWrong, ask: Callable[[Ai | None], dict]) -> None:
    assert ask(None) == ours(why)


@pytest.mark.parametrize(
    "change",
    ["answer = answer || ' It will rise.'", "steps = '[\"joker\"]'", "answer = '{Z9} is good.'"],
)
def test_an_old_text_must_pass_the_check_of_today(
    why: WhyWrong,
    ask: Callable[[Ai | None], dict],
    market: psycopg.Connection,
    change: str,
) -> None:
    assert ask(MadeUpAi(good(why)))["ai"]
    market.execute(f"UPDATE game.ai_texts SET {change}")
    assert ask(MadeUpAi()) == ours(why)


@pytest.mark.parametrize("case", PLAYED, ids=lambda case: case.kind)
def test_every_question_can_be_explained(
    games: Games, market: psycopg.Connection, ask: Callable[[Ai | None], dict], case: CardCase
) -> None:
    ask_case(games, market, case, "me")
    games.answer("me", 1, case.day, case.given)
    assert ask(None)["text"]
