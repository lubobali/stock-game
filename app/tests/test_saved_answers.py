"""Real answers of the AI, saved from our test runs: the good ones still pass the check of today.

A check that refuses everything would be safe, but then nobody would ever see the AI Coach.
"""

import json

import psycopg
import pytest
from play_card_case import CardCase, ask_case, read_card_cases
from play_case import Case, fill_library, play_case, read_cases
from run_cases import FILE
from test_card_cases import games as new_games  # noqa: F401
from test_coach import games as old_games  # noqa: F401

from stock_app import coach, example, explain
from stock_app.game import Games


def good_texts(name: str, case: int, of: str | None = None) -> list[str]:
    lines = (FILE.parent / name).read_text().splitlines()
    answers = [one for one in map(json.loads, lines) if one["case"] == case and not one["wrong"]]
    return [one["text"] for one in answers if one["text"] and one.get("of") == of]


@pytest.mark.parametrize("case", read_cases(), ids=lambda case: str(case.id))
def test_the_coach_about_the_older_questions(
    old_games: Games,  # noqa: F811
    market: psycopg.Connection,
    case: Case,
) -> None:
    now = play_case(old_games, market, case, "me")
    fill_library(market, case, now.level)
    story = coach.read_story(market, now)
    for text in good_texts("answers.jsonl", case.id):
        assert (coach.check(text, story), text) == (None, text)


@pytest.mark.parametrize("run", ["card_answers_1.jsonl", "card_answers_2.jsonl"])
@pytest.mark.parametrize("case", read_card_cases(), ids=lambda case: case.kind)
def test_the_new_questions(
    new_games: Games,  # noqa: F811
    market: psycopg.Connection,
    case: CardCase,
    run: str,
) -> None:
    ask_case(new_games, market, case, "coach")
    story = coach.read_story(market, new_games.answer("coach", 1, case.day, case.given))
    # Only since the second run the AI has to say these two reasons.
    early = run == "card_answers_1.jsonl" and case.kind in ("concentration", "diversification")
    for text in good_texts(run, case.id, "coach"):
        assert (coach.check(text, story), text) == ("missing" if early else None, text)
    ask_case(new_games, market, case, "example")
    now = new_games.answer("example", 1, case.day, case.answer)
    if moment := example.moment_on(market, now, case.day):
        for text in good_texts(run, case.id, "example"):
            assert (explain.check(text, moment), text) == (None, text)
