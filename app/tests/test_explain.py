"""The AI explains the example: asked once, checked, saved, and never awaited by the game."""

from collections.abc import Callable
from threading import Barrier, Thread

import psycopg
import pytest
from build_library import build
from clicks import in_order, me
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool

from stock_app.ai import Ai, Message, Reply
from stock_app.example import Moment, moment_on
from stock_app.explain import told
from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.web import create_app
from stock_app.words import moved, similar

ASKED = {"game": 1, "step": 1, "day": 1}


class MadeUpAi:
    """Stands for Databricks. It keeps all questions."""

    def __init__(self, answer: Callable[[], Reply]) -> None:
        self.answer, self.asked = answer, []

    def ask(self, messages: list[Message], tools: list[Message] | None = None) -> Reply:
        self.asked.append(messages)
        return self.answer()


def says(text: object) -> Callable[[], Reply]:
    return lambda: Reply({"role": "assistant", "content": text}, None, 1.5)


@pytest.fixture
def games(pool: ConnectionPool, market: psycopg.Connection) -> Games:
    """The first question is answered right."""
    build(market)
    games = Games(pool, in_order, rules=2)
    games.create_tables()
    now = games.start("me", 1)
    games.answer("me", 1, 1, now.question.answer)
    return games


@pytest.fixture
def moment(games: Games, market: psycopg.Connection) -> Moment:
    return moment_on(market, me(games), 1)


@pytest.fixture
def client(pool: ConnectionPool, games: Games) -> Callable[[Ai], TestClient]:
    return lambda ai: TestClient(create_app(Progress(pool), pool, games, "me", ai))


def good(moment: Moment) -> str:
    found = moment.found
    same = similar(found.name, found.facts, moment.stock, moment.now, moment.names)
    return f"{same} In the 10 days after, {found.name} {moved(found.after)}."


def test_a_good_text_is_shown_and_asked_once(
    client: Callable[[Ai], TestClient], moment: Moment, market: psycopg.Connection
) -> None:
    ai = MadeUpAi(says(good(moment).replace(". ", ".\n")))
    page = client(ai)
    for _ in range(3):
        assert page.post("/api/explain", json=ASKED).json() == {"text": good(moment)}
    assert len(ai.asked) == 1
    saved = market.execute("SELECT kind, day, answer, problem, seconds FROM game.ai_texts")
    assert saved.fetchall() == [("example", 1, good(moment), None, 1.5)]


@pytest.mark.parametrize(
    ("answer", "why"),
    [
        (says("Now buy it."), "word"),
        (says(None), "empty"),
        (says(["a list"]), "empty"),
        (lambda: Reply(None, "busy", 0), "busy"),
        (lambda: Reply(None, "slow", 6), "slow"),
    ],
)
def test_a_bad_text_is_saved_but_never_shown(
    client: Callable[[Ai], TestClient],
    market: psycopg.Connection,
    answer: Callable[[], Reply],
    why: str,
) -> None:
    ai = MadeUpAi(answer)
    page = client(ai)
    for _ in range(2):
        assert page.post("/api/explain", json=ASKED).json() == {"text": None}
    assert len(ai.asked) == 1
    assert market.execute("SELECT problem FROM game.ai_texts").fetchall() == [(why,)]


def test_what_happened_next_must_be_there(
    client: Callable[[Ai], TestClient], moment: Moment, market: psycopg.Connection
) -> None:
    ai = MadeUpAi(says(good(moment).split(" In the 10")[0]))
    assert client(ai).post("/api/explain", json=ASKED).json() == {"text": None}
    assert market.execute("SELECT problem FROM game.ai_texts").fetchall() == [("missing",)]


def test_two_windows_ask_once(client: Callable[[Ai], TestClient], moment: Moment) -> None:
    ai, together, answers = MadeUpAi(says(good(moment))), Barrier(4), []
    page = client(ai)

    def ask() -> None:
        together.wait()
        answers.append(page.post("/api/explain", json=ASKED).status_code)

    threads = [Thread(target=ask) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert (answers, len(ai.asked)) == ([200] * 4, 1)


def test_the_database_is_free_while_the_ai_thinks(
    client: Callable[[Ai], TestClient], pool: ConnectionPool
) -> None:
    free = []

    def look() -> Reply:
        stats = pool.get_stats()
        free.append(stats["pool_size"] == stats["pool_available"])
        return Reply(None, "slow", 6)

    client(MadeUpAi(look)).post("/api/explain", json=ASKED)
    assert free == [True]


def test_only_after_the_right_answer(
    client: Callable[[Ai], TestClient], games: Games, market: psycopg.Connection
) -> None:
    ai = MadeUpAi(says("Hello"))
    page = client(ai)
    assert page.post("/api/explain", json={**ASKED, "day": 11}).status_code == 404
    assert page.post("/api/explain", json={**ASKED, "step": 2}).status_code == 409
    other = {"Sec-Fetch-Site": "cross-site"}
    assert page.post("/api/explain", json=ASKED, headers=other).status_code == 403
    market.execute("DELETE FROM market.examples")
    assert page.post("/api/explain", json=ASKED).json() == {"text": None}
    assert ai.asked == []


def test_the_ai_knows_only_the_example(moment: Moment) -> None:
    text = told(moment)
    found = moment.found
    for part in (found.name, f"{found.date:%B %Y}", moment.stock, moved(found.after)):
        assert part in text
    # Nothing about today's date in the game, my money, the other stocks or later days.
    assert "2020" not in text
    assert "$" not in text
    assert len(text) < 450


def test_an_old_text_must_pass_the_check_of_today(
    client: Callable[[Ai], TestClient], moment: Moment, market: psycopg.Connection
) -> None:
    page = client(MadeUpAi(says(good(moment))))
    page.post("/api/explain", json=ASKED)
    market.execute("UPDATE game.ai_texts SET answer = answer || ' It is a sure winner.'")
    assert page.post("/api/explain", json=ASKED).json() == {"text": None}
