"""The 20 lost levels with the real AI: the first coach, and the one that reads the whole level.

PYTHONPATH=jobs python tools/run_coach_cases.py RUN PROFILE PAUSE    Asks what is not there yet
PYTHONPATH=jobs python tools/run_coach_cases.py RUN                  Counts the saved answers

Everything in it is made up, so the answers may be public. A bad answer stays: nothing is asked
again. How it is counted was fixed before the first run.
"""

import json
import sys
import tempfile
from collections.abc import Sequence
from itertools import product
from pathlib import Path
from statistics import median
from time import sleep
from typing import NamedTuple

import psycopg
from build_library import CREATE
from databricks.sdk.config import Config
from local_postgres import local_postgres
from made_up_market import add_ai_results, add_prices, create_market
from play_coach_case import FOLDER, CoachCase, play_coach_case, read_coach_cases
from psycopg_pool import ConnectionPool

from stock_app import coach, talk
from stock_app.ai import MODEL, Ai, Databricks, sender
from stock_app.database import open_pool
from stock_app.game import Games
from stock_app.review import read_review
from stock_app.rules import bots_to_beat
from stock_app.saves import ended_levels

ANSWERS = {
    1: FOLDER / "coach_answers.jsonl",
    2: FOLDER / "coach_answers_2.jsonl",
    3: FOLDER / "coach_answers_3.jsonl",
}
WAYS = ("first", "whole level")
FIRST = {"wrong_answer": "joker"}  # The other reasons have the same name in both.


class Answer(NamedTuple):
    """`wrong` is why the page would show our own sentence. None: it shows the text of the AI."""

    case: int
    way: str
    model: str
    reason: str
    text: str | None
    wrong: str | None
    seconds: float


def read_answers(file: Path) -> list[Answer]:
    if not file.exists():
        return []
    return [Answer(**json.loads(line)) for line in file.read_text().splitlines()]


def points(way: str, answers: Sequence[Answer], cases: Sequence[CoachCase]) -> dict[str, object]:
    """The right reason counts only if the page shows the text."""
    reasons = {case.id: case.reasons for case in cases}
    mine = [one for one in answers if one.way == way]
    shown = [one for one in mine if one.wrong is None]
    return {
        "cases": len(mine),
        "AI text used": len(shown),
        "right reason": sum(one.reason in reasons[one.case] for one in shown),
        "best reason": sum(one.reason == reasons[one.case][0] for one in shown),
        "slow or busy": sum(one.wrong in ("slow", "busy") for one in mine),
        "middle seconds": round(median(one.seconds for one in mine), 1) if mine else None,
        "slowest seconds": round(max(one.seconds for one in mine), 1) if mine else None,
    }


def ask(
    ai: Ai, pool: ConnectionPool, market: psycopg.Connection, case: CoachCase, way: str
) -> Answer:
    """Every case starts in a new market, so nothing is left from the one before."""
    for schema in ("game", "market"):
        market.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
    create_market(market)
    market.execute(CREATE)
    add_prices(market, "prices-1")
    add_ai_results(market, "ai-1")
    games = Games(pool, lambda _: 0)
    games.create_tables()
    now = play_coach_case(games, market, case, "me")
    if way == "first":
        story = coach.read_story(market, now)
        reason = FIRST.get(story.lesson.reason, story.lesson.reason)
        text, wrong, seconds = coach.write(ai, story)
    else:
        end = ended_levels(market, "me", now.game, now.step)[-1]
        review = read_review(market, now, end.why, bots_to_beat(now.stage))
        text, reason, wrong, seconds = talk.write(ai, review)
    return Answer(case.id, way, MODEL, reason, text, wrong, round(seconds, 2))


def run(ai: Ai, pause: float, file: Path, cases: Sequence[CoachCase]) -> None:
    done = {(one.case, one.way) for one in read_answers(file)}
    with (
        tempfile.TemporaryDirectory() as folder,
        local_postgres(Path(folder) / "data") as settings,
        open_pool(settings) as pool,
        psycopg.connect(
            host=settings["PGHOST"],
            user=settings["PGUSER"],
            dbname=settings["PGDATABASE"],
            autocommit=True,
        ) as market,
    ):
        for case, turn in product(cases, (0, 1)):
            way = WAYS[(case.id + turn) % 2]  # Each way is the first one in half of the cases.
            if (case.id, way) in done:
                continue
            answer = ask(ai, pool, market, case, way)
            with file.open("a") as lines:
                lines.write(json.dumps(answer._asdict()) + "\n")
            print(case.id, way, answer.wrong or "ok", flush=True)
            sleep(pause)


if __name__ == "__main__":
    number = int(sys.argv[1])
    saved, all_cases = ANSWERS[number], read_coach_cases(number)
    if len(sys.argv) > 2:
        run(Databricks(sender(Config(profile=sys.argv[2]))), float(sys.argv[3]), saved, all_cases)
    for way in WAYS:
        print(way, points(way, read_answers(saved), all_cases))
