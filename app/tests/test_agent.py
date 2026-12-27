"""The agent with made-up answers of the AI. The tools, the game and the search are real."""

import json
from collections.abc import Callable

import psycopg
import pytest
from build_library import CREATE
from clicks import in_order
from play_case import fill_library, play_case, read_cases
from psycopg_pool import ConnectionPool

from stock_app.agent import QUESTIONS, SECONDS, Written, write_with_tools
from stock_app.ai import Message, Reply
from stock_app.coach import Story, read_story
from stock_app.game import Games
from stock_app.tools import LOOK, SEARCH, TOOLS, Tools

LAST = "Harbor Coffee"  # The stock that cost the most in case 13, bought on day 1
Wish = tuple[object, object]
Setup = Callable[[int], tuple[Story, Callable[..., Tools], Callable[..., Written]]]


class Script:
    """Gives the prepared answers. A list is the wishes of one message, a string is the text."""

    def __init__(self, *answers: list[Wish] | str | None) -> None:
        self.answers, self.heard = list(answers), []

    def ask(self, messages: list[Message], tools: list[Message] | None = None) -> Reply:
        assert tools == TOOLS
        self.heard = json.loads(json.dumps(messages))
        answer = self.answers.pop(0)
        if answer is None:
            return Reply(None, "busy", 0)
        if isinstance(answer, str):
            return Reply({"role": "assistant", "content": answer}, None, 0)
        calls = [
            {"id": f"call-{n}", "type": "function", "function": {"name": name, "arguments": wish}}
            for n, (name, wish) in enumerate(answer)
        ]
        return Reply({"role": "assistant", "content": None, "tool_calls": calls}, None, 0)


@pytest.fixture
def setup(pool: ConnectionPool, market: psycopg.Connection) -> Setup:
    market.execute(CREATE)
    games = Games(pool, in_order, rules=2)
    games.create_tables()

    def play(number: int) -> tuple[Story, Callable[..., Tools], Callable[..., Written]]:
        case = read_cases()[number - 1]
        now = play_case(games, market, case, "me")
        fill_library(market, case, now.level)
        story = read_story(market, now)
        return (
            story,
            lambda: Tools(pool, now, story.lesson),
            lambda ai, **more: write_with_tools(ai, pool, now, story.lesson, **more),
        )

    return play


def search(stock: str = LAST, day: object = 1, **more: object) -> Wish:
    return (SEARCH, json.dumps({"stock": stock, "day": day, **more}))


LOOKS = (LOOK, "{}")
MISTAKE = f"{LAST} cost you $648.00. You bought it on day 1."


def good(story: Story) -> str:
    old = story.moment.found
    return (
        f"{MISTAKE} {old.name} looked similar in {old.date:%B %Y}: it rose"
        f" {old.facts.week / 10:.1f}% that week. In the 10 days after, {old.name} rose 3.1%."
    )


def test_both_tools_and_then_the_answer(setup: Setup) -> None:
    story, _, write = setup(13)
    ai = Script([LOOKS], [search()], good(story))
    written = write(ai)
    assert written[:2] == (good(story), None)
    assert written.steps == [LOOK, SEARCH]
    [_, _, _, looked, _, found] = ai.heard
    assert "Harbor Coffee cost you the most: $648.00" in looked["content"]
    assert story.moment.found.name in found["content"]


def test_two_wishes_in_one_message(setup: Setup) -> None:
    story, _, write = setup(13)
    assert write(Script([LOOKS, search()], good(story))).wrong is None


@pytest.mark.parametrize("number", range(1, 21))
def test_the_tools_find_the_same_as_our_code(setup: Setup, number: int) -> None:
    story, tools, _ = setup(number)
    mine = tools()
    looked = json.loads(mine.use(LOOK, "{}"))
    if story.lesson.slot is None:
        assert looked["answer_word_for_word"] == story.text
        return
    assert looked["mistake"] == story.lesson.text
    mine.use(SEARCH, json.dumps(looked["about"]))
    assert mine.story().moment == story.moment


@pytest.mark.parametrize(
    ("name", "wish"),
    [
        ("buy", "{}"),
        (None, "{}"),
        (LOOK, '{"player": "ana"}'),
        (LOOK, "[]"),
        search(player="ana"),
        search(last_date="2030-01-01"),
        (SEARCH, "{}"),
        (SEARCH, "not json"),
        (SEARCH, None),
        search("Tesla"),
        search("A"),
        search(day=0),
        search(day=-1),
        search(day="1"),
        search(day=1.5),
        search(day=14),  # The try ended on day 13.
        search(day=30),
    ],
)
def test_wrong_wishes(setup: Setup, name: object, wish: object) -> None:
    _, tools, _ = setup(13)
    mine = tools()
    assert list(json.loads(mine.use(name, wish))) == ["error"]
    assert mine.steps == []
    assert mine.story().moment is None


def test_the_ai_can_correct_a_wrong_wish(setup: Setup) -> None:
    story, _, write = setup(13)
    ai = Script([LOOKS], [search(day=30)], [search()], good(story))
    assert write(ai).wrong is None


def test_the_same_wish_twice(setup: Setup) -> None:
    _, tools, _ = setup(13)
    mine = tools()
    mine.use(*LOOKS)
    assert "already" in mine.use(*LOOKS)
    mine.use(*search())
    assert "already" in mine.use(*search())
    assert "already" in mine.use(*search(day=2))
    assert mine.steps == [LOOK, SEARCH]


def test_an_example_without_a_search_is_refused(setup: Setup) -> None:
    story, _, write = setup(13)
    written = write(Script([LOOKS], good(story)))
    assert written.wrong is not None
    assert written.steps == [LOOK]


def test_an_answer_without_a_look_is_refused(setup: Setup) -> None:
    story, _, write = setup(13)
    assert write(Script(good(story))).wrong == "no look"
    assert write(Script([search()], good(story))).wrong == "no look"


def test_no_more_than_four_questions(setup: Setup) -> None:
    _, _, write = setup(13)
    ai = Script(*[[LOOKS]] * 10)
    assert write(ai).wrong == "too many questions"
    assert len(ai.answers) == 10 - QUESTIONS


def test_no_new_question_after_the_time(setup: Setup) -> None:
    _, _, write = setup(13)
    times = iter([0, 0, SECONDS + 1, SECONDS + 1])
    ai = Script([LOOKS], "never asked")
    assert write(ai, clock=lambda: next(times))[:2] == (None, "slow")
    assert ai.answers == ["never asked"]


@pytest.mark.parametrize("when", [0, 1, 2])
def test_a_busy_ai(setup: Setup, when: int) -> None:
    _, _, write = setup(13)
    assert write(Script(*[[LOOKS], [search()]][:when], None))[:2] == (None, "busy")


@pytest.mark.parametrize("wishes", ["now", [1], [{}], [{"id": "1", "function": None}]])
def test_a_broken_message(setup: Setup, wishes: object) -> None:
    class Broken:
        def ask(self, messages: list[Message], tools: list[Message] | None = None) -> Reply:
            return Reply({"tool_calls": wishes}, None, 0)

    _, _, write = setup(13)
    assert write(Broken())[:2] == (None, "form")


def test_the_ai_hears_nothing_from_later_or_about_the_player(setup: Setup) -> None:
    story, _, write = setup(13)
    ai = Script([LOOKS], [search()], good(story))
    write(ai)
    heard = json.dumps(ai.heard)
    assert "2020" not in heard  # The dates of the level
    assert '"me"' not in heard
    assert "ChatGPT" not in heard
