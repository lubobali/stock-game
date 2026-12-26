"""The 20 cases for the helper: plays one with the real game, in the made-up market.

They were written before the helper existed, and they must not change after its first run.
"""

import json
from datetime import date
from pathlib import Path
from typing import Literal, NamedTuple

import psycopg
from build_library import CREATE, MOVES
from made_up_market import AIS, NAMES, SLOTS, date_of
from stock_engine.play import Order

from stock_app.facts import Facts, read_facts
from stock_app.game import Games
from stock_app.library import direction, vector
from stock_app.position import Position

FILE = Path(__file__).parents[1] / "evals" / "cases.json"
AFTER = 10

Reason = Literal["wrong_answer", "lost_most", "never_bought", "same_money", "bots_better"]


class Old(NamedTuple):
    """An example of the library. Its numbers are those of the asked stock, plus `off`."""

    name: str
    ended: int
    off: dict[str, int]
    after: int

    def numbers(self, asked: Facts) -> Facts:
        return Facts(*(n + self.off.get(name, 0) for name, n in asked._asdict().items()))

    def ended_on(self, today: int) -> date:
        """`ended` counts trading days from the day of the level: -1 is yesterday."""
        return date_of(today + self.ended)

    def began_on(self, today: int) -> date:
        return date_of(today + self.ended - AFTER)


class Case(NamedTuple):
    """`asks` is the stock and the day for which an example is searched."""

    id: int
    tests: str
    level: int
    trades: list[tuple[int, str, str, int]]
    wrong: tuple[int, str] | None
    bots: int
    library: list[Old]
    ended: int
    why: str
    reason: Reason
    stock: str | None
    asks: tuple[str, int] | None
    same_way: list[str]
    example: str | None


def read_cases() -> list[Case]:
    return [
        Case(**one | {"library": [Old(**old) for old in one["library"]]})
        for one in json.loads(FILE.read_text())
    ]


def set_bots(connection: psycopg.Connection, level: int, total: int) -> None:
    """Every bot has this money on day 30."""
    where = [total, list(AIS), level]
    connection.execute(
        "UPDATE market.ai_days SET total = %s WHERE player = ANY(%s) AND level = %s AND day = 30",
        where,
    )
    connection.execute(
        "UPDATE market.ai_results SET total = %s WHERE player = ANY(%s) AND level = %s", where
    )


def play_case(games: Games, connection: psycopg.Connection, case: Case, player: str) -> Position:
    """`games` must open the sets in order, so set 2 is level 2. The levels before are passed."""
    for level in range(1, case.level):
        set_bots(connection, level, 1)
        _play(games, player, level, [], None)
    set_bots(connection, case.level, case.bots)
    return _play(games, player, case.level, case.trades, case.wrong)


def _play(
    games: Games,
    player: str,
    level: int,
    trades: list[tuple[int, str, str, int]],
    wrong: tuple[int, str] | None,
) -> Position:
    now = games.start(player, level)
    while True:
        if now.question:
            given = wrong[1] if wrong and wrong[0] == now.day else now.question.answer
            now = games.answer(player, level, now.day, given)
        if now.finished:
            return now
        orders = [Order(slot, side, n) for day, side, slot, n in trades if day == now.day]
        now = games.play(player, level, now.day, orders)


def fill_library(connection: psycopg.Connection, case: Case, level: int) -> None:
    """The library has only the examples of this case."""
    connection.execute(CREATE)
    connection.execute("DELETE FROM market.examples")
    if case.asks is None:
        return
    slot, day = case.asks
    [(version,)] = connection.execute("SELECT version FROM market.live").fetchall()
    asked = read_facts(connection, version, level, day)[slot]
    names = "SELECT name, stock FROM market.levels WHERE level = %s"
    own = dict(connection.execute(names, [level]).fetchall())
    for old in case.library:
        numbers = old.numbers(asked)
        ways = [direction(name, getattr(numbers, name)) for name in MOVES]
        connection.execute(
            f"INSERT INTO market.examples VALUES ({', '.join(['%s'] * 15)})",
            [
                *(version, own.get(old.name, old.name), old.name),
                *(old.began_on(day), old.ended_on(day)),
                *(*numbers, old.after, ways, vector(numbers)),
            ],
        )


def name_of(slot: str) -> str:
    return NAMES[SLOTS.index(slot)]
