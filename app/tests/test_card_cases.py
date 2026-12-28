"""The 10 cases for the new questions: our explanation and the example are the expected ones."""

import hashlib
import json
import re

import psycopg
import pytest
from clicks import in_order
from play_card_case import FILE, CardCase, ask_case, read_card_cases
from play_case import name_of
from psycopg_pool import ConnectionPool
from test_cases import judge

from stock_app import cards, coach, example, explain
from stock_app.facts import read_facts
from stock_app.game import Games
from stock_app.lesson import find_lesson
from stock_app.words import moved, similar

CASES = read_card_cases()
LOCKED = "d47e85ee0d043c807feb063ec3c31e04deb9bacababe91cd23fe00fbb5ea922c"
each = pytest.mark.parametrize("case", CASES, ids=lambda case: case.kind)


@pytest.fixture
def games(pool: ConnectionPool, market: psycopg.Connection) -> Games:
    games = Games(pool, in_order, rules=3)  # A wrong answer ends the level.
    games.create_tables()
    return games


def test_every_new_question_has_one_locked_case() -> None:
    """If the code does not agree with a case, then the code changes, never the case."""
    assert {case.kind for case in CASES} == set(cards.WORDS)
    assert len(CASES) == len(cards.WORDS)
    assert hashlib.sha256(FILE.read_bytes()).hexdigest() == LOCKED


@each
def test_the_judge_finds_the_same_example(
    games: Games, market: psycopg.Connection, case: CardCase
) -> None:
    now = ask_case(games, market, case, "me")
    asked = read_facts(market, now.versions.prices, now.level, case.day)[case.answer]
    assert judge(case, asked) == case.example


@each
def test_why_a_life_was_lost(games: Games, market: psycopg.Connection, case: CardCase) -> None:
    ask_case(games, market, case, "me")
    now = games.answer("me", 1, case.day, case.given)
    lesson = find_lesson(market, now)
    assert (lesson.slot, lesson.text) == (case.answer, case.lesson)
    assert lesson.asks.same_way == case.same_way
    story = coach.read_story(market, now)
    assert (story.moment and story.moment.found.name) == case.example
    # An AI that says exactly our sentences passes the check. A wrong name does not.
    text = re.sub(
        r"A similar moment was (.*?) in (\w+ \d+)", r"\1 looked similar in \2", story.text
    )
    assert coach.check(text, story) is None
    other = next(s for s in "ABCDE" if s not in (case.answer, case.given))
    changed = text.replace(name_of(case.answer), name_of(other))
    assert coach.check(changed, story) is not None


@each
def test_the_example_after_a_right_answer(
    games: Games, market: psycopg.Connection, case: CardCase
) -> None:
    ask_case(games, market, case, "me")
    now = games.answer("me", 1, case.day, case.answer)
    moment = example.moment_on(market, now, case.day)
    assert (moment and moment.found.name) == case.example
    if moment:
        old, stock, asked, numbers = moment
        text = similar(old.name, old.facts, stock, asked, numbers)
        after = f" In the 10 days after, {old.name} {moved(old.after)}."
        assert explain.check(text + after, moment) is None


@pytest.mark.parametrize("kind", ["concentration", "diversification", "52-week low"])
def test_the_ai_must_say_the_reason_if_it_is_no_number(
    games: Games, market: psycopg.Connection, kind: str
) -> None:
    [case] = [case for case in CASES if case.kind == kind]
    ask_case(games, market, case, "me")
    story = coach.read_story(market, games.answer("me", 1, case.day, case.given))
    old = story.moment.found
    text = (
        f"You said {name_of(case.given)}, but the right answer was {name_of(case.answer)}."
        f" {old.name} looked similar in {old.date:%B %Y}."
        f" In the 10 days after, {old.name} {moved(old.after)}."
    )
    assert coach.check(text, story) == "missing"


def test_a_true_answer_of_the_ai_is_not_refused(games: Games, market: psycopg.Connection) -> None:
    """Case 6 of the second run was refused for a small "you". That was too strict."""
    saved = (FILE.parent / "card_answers_2.jsonl").read_text()
    answers = [json.loads(line) for line in saved.splitlines()]
    texts = {one["case"]: one["text"] for one in answers if one["of"] == "coach"}
    [case] = [case for case in CASES if case.kind == "concentration"]
    ask_case(games, market, case, "me")
    story = coach.read_story(market, games.answer("me", 1, case.day, case.given))
    assert coach.check(texts[case.id], story) is None
