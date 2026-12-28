"""The 10 cases of the new questions with the real AI: the coach, and the example after an answer.

PYTHONPATH=jobs python tools/run_card_cases.py RUN PROFILE PAUSE    Asks only what is missing
PYTHONPATH=jobs python tools/run_card_cases.py RUN                  Only counts

PAUSE is in seconds. RUN is 1 or 2. Between the two only one thing changed: the coach has to say
the reason if it is no number. Everything in it is made up, so the answers may be public. A bad
answer stays: nothing is asked again.
"""

import json
import sys
import tempfile
from collections import Counter
from pathlib import Path
from time import sleep
from typing import Literal, NamedTuple

import psycopg
from databricks.sdk.config import Config
from local_postgres import local_postgres
from made_up_market import add_ai_results, add_prices, create_market
from play_card_case import FILE, CardCase, ask_case, read_card_cases
from psycopg_pool import ConnectionPool

from stock_app import coach, explain
from stock_app.ai import MODEL, Ai, Databricks, sender
from stock_app.database import open_pool
from stock_app.example import moment_on
from stock_app.game import Games

Text = Literal["coach", "example"]
TEXTS: tuple[Text, ...] = ("coach", "example")


class Answer(NamedTuple):
    """`wrong` is the reason why the page would show our own sentence. None: it shows the text."""

    case: int
    of: Text
    model: str
    text: str | None
    wrong: str | None
    seconds: float


def read_answers(file: Path) -> list[Answer]:
    if not file.exists():
        return []
    return [Answer(**json.loads(line)) for line in file.read_text().splitlines()]


def ask(
    ai: Ai, pool: ConnectionPool, market: psycopg.Connection, case: CardCase, of: Text
) -> Answer | None:
    """None: there is no similar moment, so nobody asks the AI."""
    for schema in ("game", "market"):
        market.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
    create_market(market)
    add_prices(market, "prices-1")
    add_ai_results(market, "ai-1")
    games = Games(pool, lambda _: 0, rules=3)  # A wrong answer ends the level.
    games.create_tables()
    ask_case(games, market, case, "me")
    if of == "coach":
        now = games.answer("me", 1, case.day, case.given)
        return Answer(case.id, of, MODEL, *coach.write(ai, coach.read_story(market, now)))
    now = games.answer("me", 1, case.day, case.answer)
    moment = moment_on(market, now, case.day)
    return Answer(case.id, of, MODEL, *explain.write(ai, moment)) if moment else None


def run(ai: Ai, pause: float, file: Path) -> None:
    done = {(one.case, one.of) for one in read_answers(file)}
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
        for case in read_card_cases():
            for of in TEXTS:
                if (case.id, of) in done or (answer := ask(ai, pool, market, case, of)) is None:
                    continue
                with file.open("a") as lines:
                    lines.write(json.dumps(answer._asdict()) + "\n")
                print(case.id, of, answer.wrong or "ok", flush=True)
                sleep(pause)


if __name__ == "__main__":
    answers = FILE.parent / f"card_answers_{int(sys.argv[1])}.jsonl"
    if len(sys.argv) > 2:
        run(Databricks(sender(Config(profile=sys.argv[2]))), float(sys.argv[3]), answers)
    for of in TEXTS:
        found = Counter(one.wrong or "used" for one in read_answers(answers) if one.of == of)
        print(of, dict(found))
