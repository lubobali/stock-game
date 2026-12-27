"""The 20 cases with the real AI, once the simple way and once with tools.

PYTHONPATH=jobs python tools/run_cases.py PROFILE PAUSE_SECONDS    Asks only what is not there yet
PYTHONPATH=jobs python tools/run_cases.py                          Only counts evals/answers.jsonl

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
from typing import Literal, NamedTuple

import psycopg
from databricks.sdk.config import Config
from local_postgres import local_postgres
from made_up_market import add_ai_results, add_prices, create_market
from play_case import FILE, Case, fill_library, name_of, play_case, read_cases
from psycopg_pool import ConnectionPool

from stock_app.agent import write_with_tools
from stock_app.ai import MODEL, Ai, Databricks, sender
from stock_app.coach import read_story, write
from stock_app.database import open_pool
from stock_app.game import Games
from stock_app.lesson import WITHOUT_STOCK

ANSWERS = FILE.parent / "answers.jsonl"
WAYS: tuple["Way", ...] = ("simple", "agent")
Way = Literal["simple", "agent"]


class Answer(NamedTuple):
    """`wrong` is the reason why the page would show our own sentence. None: it shows the text."""

    case: int
    way: Way
    model: str
    text: str | None
    wrong: str | None
    seconds: float
    steps: list[str]


def read_answers(file: Path = ANSWERS) -> list[Answer]:
    if not file.exists():
        return []
    return [Answer(**json.loads(line)) for line in file.read_text().splitlines()]


def save(answer: Answer, file: Path = ANSWERS) -> None:
    with file.open("a") as lines:
        lines.write(json.dumps(answer._asdict()) + "\n")


def right_mistake(case: Case, text: str) -> bool:
    """It names the right stock, or it says our sentence if no stock is the reason."""
    return (WITHOUT_STOCK[case.reason] if case.stock is None else name_of(case.stock)) in text


def right_example(case: Case, text: str) -> bool:
    """The expected one and no other, or none at all if there is none."""
    named = {old.name for one in read_cases() for old in one.library if old.name in text}
    own = {name_of(slot) for slot in "ABCDE"}
    return named - own == ({case.example} if case.example else set())


def points(way: Way, answers: Sequence[Answer]) -> dict[str, object]:
    cases = {case.id: case for case in read_cases()}
    mine = [one for one in answers if one.way == way]
    shown = [(cases[one.case], one.text or "") for one in mine if one.wrong is None]
    seconds = [one.seconds for one in mine]
    return {
        "cases": len(mine),
        "AI text used": len(shown),
        "right mistake": sum(right_mistake(*one) for one in shown),
        "right example": sum(right_example(*one) for one in shown),
        "points": sum(right_mistake(*one) and right_example(*one) for one in shown),
        "slow or busy": sum(one.wrong in ("slow", "busy") for one in mine),
        "middle seconds": round(median(seconds), 1) if seconds else None,
        "slowest seconds": round(max(seconds), 1) if seconds else None,
    }


def ask(ai: Ai, pool: ConnectionPool, market: psycopg.Connection, case: Case, way: Way) -> Answer:
    """Every case starts in a new market, so nothing is left from the one before."""
    for schema in ("game", "market"):
        market.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
    create_market(market)
    add_prices(market, "prices-1")
    add_ai_results(market, "ai-1")
    games = Games(
        pool, lambda _: 0, rules=2
    )  # Always the first set that is left: set 2 is level 2.
    games.create_tables()
    now = play_case(games, market, case, "me")
    fill_library(market, case, now.level)
    story = read_story(market, now)
    if way == "simple":
        return Answer(case.id, way, MODEL, *write(ai, story), [])
    return Answer(case.id, way, MODEL, *write_with_tools(ai, pool, now, story.lesson))


def run(ai: Ai, pause: float, file: Path = ANSWERS) -> None:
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
        for case, turn in product(read_cases(), (0, 1)):
            way = WAYS[(case.id + turn) % 2]  # Each way is the first one in half of the cases.
            if (case.id, way) in done:
                continue
            answer = ask(ai, pool, market, case, way)
            save(answer, file)
            print(case.id, way, answer.wrong or "ok", flush=True)
            sleep(pause)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run(Databricks(sender(Config(profile=sys.argv[1]))), float(sys.argv[2]))
    for way in WAYS:
        print(way, points(way, read_answers()))
