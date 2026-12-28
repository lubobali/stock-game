"""Behind the game: the way of the data from the price files to the game, with real numbers.

What is in the game's own database is counted when the page opens. The game may not read the
tables of the pipeline, because they show the future of every level. So their numbers are measured
by hand and saved with their date in behind.json. Nothing here shows a price, a stock or a date of
a level.
"""

from pathlib import Path

import psycopg

from stock_app.market import open_levels
from stock_app.strict import Strict

SAVED = Path(__file__).with_name("behind.json")
COUNT = """
SELECT (SELECT count(DISTINCT level) FROM market.levels WHERE version = live.version),
    (SELECT count(*) FROM market.level_prices WHERE version = live.version),
    (SELECT count(*) FROM market.level_clues WHERE version = live.version)
FROM market.live WHERE version IS NOT NULL
"""
MOMENTS = "SELECT count(*) FROM market.examples JOIN market.live ON live.version = examples.prices"


class Check(Strict):
    """How many bad rows it found in the real data, and in the copy with planted mistakes."""

    gate: int
    short: str
    name: str
    real: int
    broken: int


class Run(Strict):
    """One test of the coach on lost games that it had never seen."""

    games: int
    shown: int
    untrue: int


class Measured(Strict):
    measured: str
    last_run: str
    tasks: int
    minutes: int
    files: int
    years: int
    lines: int
    clean: int
    broken_on: str
    checks: list[Check]
    coach: list[Run]


class Live(Strict):
    """`moments`: how many old moments the Joker searches."""

    levels: int
    prices: int
    clues: int
    moments: int
    answers: int
    bot_games: int


class Behind(Strict):
    pipeline: Measured
    live: Live | None


def show_behind(connection: psycopg.Connection) -> Behind:
    pipeline = Measured.model_validate_json(SAVED.read_text())
    ready = open_levels(connection)
    if ready is None:
        return Behind(pipeline=pipeline, live=None)
    levels, prices, clues = connection.execute(COUNT).fetchone()
    return Behind(
        pipeline=pipeline,
        live=Live(
            levels=levels,
            prices=prices,
            clues=clues,
            moments=_moments(connection),
            answers=ready.answers,
            bot_games=ready.bot_games,
        ),
    )


def _moments(connection: psycopg.Connection) -> int:
    """Its job runs after the one of the prices, so before that there is no table."""
    try:
        with connection.transaction():
            return connection.execute(MOMENTS).fetchone()[0]
    except psycopg.errors.UndefinedTable:
        return 0
