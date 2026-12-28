"""The coach: right without any AI, and an AI text only if every word is checked."""

from collections.abc import Callable

import psycopg
import pytest
from build_library import CREATE
from clicks import in_order
from fastapi.testclient import TestClient
from play_case import Case, fill_library, play_case, read_cases
from psycopg_pool import ConnectionPool

from stock_app.ai import Ai, Message, Reply
from stock_app.coach import Story, check, read_story, told
from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.web import create_app


@pytest.fixture
def games(pool: ConnectionPool, market: psycopg.Connection) -> Games:
    market.execute(CREATE)
    games = Games(pool, in_order, rules=2)
    games.create_tables()
    return games


Play = Callable[[int], Story]


@pytest.fixture
def play(games: Games, market: psycopg.Connection) -> Play:
    """Plays a case and gives what the coach knows."""

    def one(number: int) -> Story:
        case: Case = read_cases()[number - 1]
        now = play_case(games, market, case, "me")
        fill_library(market, case, now.level)
        return read_story(market, now)

    return one


class MadeUpAi:
    def __init__(self, text: str | None) -> None:
        self.text, self.asked = text, []

    def ask(self, messages: list[Message], tools: list[Message] | None = None) -> Reply:
        self.asked.append(messages)
        if self.text is None:
            return Reply(None, "busy", 0)
        return Reply({"role": "assistant", "content": self.text}, None, 2)


@pytest.mark.parametrize("case", read_cases(), ids=lambda case: str(case.id))
def test_the_cases_without_ai(play: Play, case: Case) -> None:
    story = play(case.id)
    assert (story.moment.found.name if story.moment else None) == case.example
    assert (case.example or "A similar moment") in story.text or case.example is None
    assert ("A similar moment" in story.text) == (case.example is not None)


GOOD = (
    "Harbor Coffee cost you $648.00. You bought it on day 1. Old Mill Paper looked similar in"
    " May 2018: Old Mill Paper {week} that week. In the 10 days after, it rose 3.1%."
)


def good(story: Story) -> str:
    old = story.moment.found
    text = GOOD.replace("{week}", f"rose {old.facts.week / 10:.1f}%")
    return text.replace("May 2018", f"{old.date:%B %Y}")


def test_a_good_text(play: Play) -> None:
    story = play(13)
    assert check(good(story), story) is None


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("$648.00", "$684.00", "number"),
        ("cost", "made", "number"),
        ("day 1", "day 11", "number"),
        ("3.1%", "2.1%", "number"),
        ("it rose", "it fell", "number"),
        ("Harbor Coffee", "Bluebird Air", "name"),
        ("You bought it on day 1.", "", None),
        ("You bought it on day 1.", "You should sell it.", "word"),
        ("Harbor Coffee cost you", "You bought Harbor Coffee cost you", "grammar"),
        ("Harbor Coffee cost you", "You bought Harbor Coffee, and it cost you", None),
        ("Harbor Coffee cost you $648.00.", "", "missing"),
        (" in November 2019", "", "missing"),  # Nobody must think that it is a stock of today.
        (" In the 10 days after, it rose 3.1%.", "", "missing"),
    ],
)
def test_changed_texts(play: Play, old: str, new: str, why: str | None) -> None:
    story = play(13)
    assert old in good(story)
    assert check(good(story).replace(old, new, 1), story) == why


def test_the_right_answer_is_not_mixed_up(play: Play) -> None:
    """The two names and all numbers are right, but the wrong one of them is called right."""
    story = play(1)
    given, right = "Northwind Energy", "Summit Software"
    assert check(story.lesson.text + _old(story), story) is None
    for bad in (
        f"You said {right}, but the right answer was {given}.",
        f"You said {given} and {right}.",
        f"You said {given}, but the right answer was {right}. The right answer was {given}.",
        f"You said {right} and {given}, but the right answer was {right}.",
    ):
        assert check(bad + _old(story), story) is not None, bad


def _old(story: Story) -> str:
    """The part about the example, in our own words."""
    return story.text.removeprefix(story.lesson.text).replace("A similar", "The similar")


def test_the_ai_gets_nothing_from_later(play: Play, games: Games) -> None:
    """The level ended on day 13: the best result, later days and the dates of the game are out."""
    story = play(13)
    text = told(story)
    assert "2020" not in text
    assert text.count("$648.00") == text.count("$") == 2  # What the stock cost, nothing else
    assert len(text) < 600


@pytest.fixture
def client(pool: ConnectionPool, games: Games) -> Callable[[Ai, str], TestClient]:
    return lambda ai, player="me": TestClient(
        create_app(Progress(pool), pool, games, player, ai), raise_server_exceptions=True
    )


def test_the_page_asks_once(
    play: Play, client: Callable[..., TestClient], market: psycopg.Connection
) -> None:
    story = play(13)
    ai = MadeUpAi(good(story))
    page = client(ai)
    for _ in range(3):
        answer = page.post("/api/coach", json={"step": 1}).json()
        assert answer == {"text": good(story), "ai": True, "steps": []}
    assert len(ai.asked) == 1
    saved = market.execute("SELECT kind, day, problem FROM game.ai_texts").fetchall()
    assert saved == [("coach", 13, None)]


@pytest.mark.parametrize("text", [None, "Buy Tesla!", ""])
def test_without_a_good_text_ours_comes(
    play: Play, client: Callable[..., TestClient], text: str | None
) -> None:
    story = play(13)
    ai = MadeUpAi(text)
    page = client(ai)
    for _ in range(2):
        answer = page.post("/api/coach", json={"step": 1}).json()
        assert answer == {"text": story.text, "ai": False, "steps": []}
    assert len(ai.asked) == 1


def test_only_my_own_lost_try(
    play: Play, client: Callable[..., TestClient], games: Games, market: psycopg.Connection
) -> None:
    ai = MadeUpAi("Hello")
    assert client(ai).post("/api/coach", json={"step": 1}).status_code == 404
    play(19)  # Level 1 is passed, level 2 is lost.
    assert client(ai).post("/api/coach", json={"step": 1}).status_code == 404
    assert client(ai, "ana").post("/api/coach", json={"step": 2}).status_code == 404
    games.start("me", 3)
    assert client(ai).post("/api/coach", json={"step": 3}).status_code == 404
    assert ai.asked == []
    assert client(ai).post("/api/coach", json={"step": 2}).status_code == 200
    other = {"Sec-Fetch-Site": "cross-site"}
    assert client(ai).post("/api/coach", json={"step": 2}, headers=other).status_code == 403


def test_an_old_text_must_pass_the_check_of_today(
    play: Play, client: Callable[..., TestClient], market: psycopg.Connection
) -> None:
    story = play(13)
    page = client(MadeUpAi(good(story)))
    assert page.post("/api/coach", json={"step": 1}).json()["ai"]
    market.execute("UPDATE game.ai_texts SET answer = answer || ' You can count on a profit.'")
    answer = page.post("/api/coach", json={"step": 1}).json()
    assert answer == {"text": story.text, "ai": False, "steps": []}
