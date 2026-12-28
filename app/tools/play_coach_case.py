"""The 20 cases for the coach that reads the whole game. Each is a lost level with its real reason.

Runs 1 and 2 missed their goal. Each time the coach got better on practice games, and the next run
has 20 new cases. They were written before the run and never change. cases.json is for the first
coach.
"""

import json
from pathlib import Path
from typing import NamedTuple

import psycopg
from made_up_market import AIS
from stock_engine.play import Order

from stock_app.game import Games
from stock_app.position import Position

FOLDER = Path(__file__).parents[1] / "evals"
FILES = {
    1: FOLDER / "coach_cases.json",
    2: FOLDER / "coach_cases_2.json",
    3: FOLDER / "coach_cases_3.json",
}


class CoachCase(NamedTuple):
    """`reasons`: the first is the best one, and the others are right too. `stock` must be named.

    `bots` has the money of the four bots on day 30. `wrong` are the days with a wrong answer.
    """

    id: int
    tests: str
    level: int
    trades: list[tuple[int, str, str, int]]
    wrong: list[int]
    bots: list[int]
    ended: int
    why: str
    reasons: list[str]
    stock: str | None


def read_coach_cases(run: int = 1) -> list[CoachCase]:
    return [CoachCase(**one) for one in json.loads(FILES[run].read_text())]


def set_bots(connection: psycopg.Connection, level: int, totals: list[int]) -> None:
    for name, total in zip(AIS, totals, strict=True):
        for table, day in (("ai_days", " AND day = 30"), ("ai_results", "")):
            connection.execute(
                f"UPDATE market.{table} SET total = %s WHERE player = %s AND level = %s{day}",
                [total, name, level],
            )


def play_coach_case(
    games: Games, connection: psycopg.Connection, case: CoachCase, player: str
) -> Position:
    """`games` must open the sets in order, so set 2 is level 2. The levels before are passed."""
    for level in range(1, case.level):
        set_bots(connection, level, [1, 1, 1, 1])
        _play(games, player, level, [], [])
    set_bots(connection, case.level, case.bots)
    return _play(games, player, case.level, case.trades, case.wrong)


def _play(
    games: Games,
    player: str,
    level: int,
    trades: list[tuple[int, str, str, int]],
    wrong: list[int],
) -> Position:
    now = games.start(player, level)
    while not now.finished:
        if now.question:
            answer = now.question.answer
            rows = now.question.card.cells if now.question.card else now.rows
            other = next(slot for slot in rows if slot != answer)
            now = games.answer(player, level, now.day, other if now.day in wrong else answer)
            continue
        orders = [Order(slot, side, n) for day, side, slot, n in trades if day == now.day]
        now = games.play(player, level, now.day, orders)
    return now
