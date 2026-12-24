"""Made-up prices and AI results, for the tests and for trying the game without real prices.

The tables are the real ones: their definitions are read from the pipeline's own code.
"""

import ast
from math import sin
from pathlib import Path

import psycopg
from stock_engine.game_round import GameRound
from stock_engine.play import Order, play_round

PIPELINE = Path(__file__).parents[2] / "pipeline" / "src" / "stock_pipeline"
SLOTS = ("A", "B", "C", "D", "E")
NAMES = ("Harbor Coffee", "Northwind Energy", "Bluebird Air", "Summit Software", "Willow Foods")
AIS = ("ChatGPT", "Claude", "Grok", "DeepSeek")
START_CASH = 1_000_000


def _tables(file: str) -> str:
    """The text of CREATE in this file. The file isn't imported, because it needs Spark."""
    for part in ast.parse((PIPELINE / file).read_text()).body:
        if isinstance(part, ast.Assign) and part.targets[0].id == "CREATE":
            return ast.literal_eval(part.value)
    raise LookupError(f"no tables in {file}")


def cents(level: int, slot: int, day: int, change: int = 0) -> int:
    """Goes up and down in its own way for every stock and level. Never below $10."""
    slow = 0.09 * sin(day / (7 + 2 * slot) + 2 * slot + level)
    fast = 0.02 * sin(day * (1.7 + slot / 3) + level) + 0.012 * sin(day * 4.1 + slot)
    trend = 0.002 * day * (1 - (slot + level) % 3)
    return round((3_000 + 2_600 * slot) * (1 + slow + fast + trend)) + change


def _clues(level: int, slot: int, day: int, change: int) -> tuple[int, int, int]:
    """This week in hundredths of a percent, and the lowest and highest price so far."""
    seen = [cents(level, slot, earlier, change) for earlier in range(-60, day + 1)]
    return round(10_000 * (seen[-1] - seen[-6]) / seen[-6]), min(seen), max(seen)


def made_up_round(level: int, change: int = 0) -> GameRound:
    rows = tuple(tuple(cents(level, s, day, change) for s in range(5)) for day in range(1, 31))
    return GameRound(SLOTS, rows, START_CASH)


def add_prices(
    connection: psycopg.Connection, version: str, levels: int = 3, change: int = 0
) -> None:
    """Save prices for these levels and make them live. `change` makes all of them different."""
    connection.execute("INSERT INTO market.versions (version) VALUES (%s)", [version])
    for level in range(1, levels + 1):
        for slot, name in enumerate(NAMES):
            connection.execute(
                "INSERT INTO market.levels VALUES (%s, %s, %s, %s, %s, '2020-01-02', '2020-02-13')",
                [version, level, SLOTS[slot], f"MADE{slot}", name],
            )
        with connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO market.level_prices"
                " VALUES (%s, %s, %s, %s, date '2020-01-01' + %s::int, %s, 1000)",
                [
                    (version, level, SLOTS[slot], day, day, cents(level, slot, day, change))
                    for slot in range(5)
                    for day in range(-60, 31)
                ],
            )
            cursor.executemany(
                "INSERT INTO market.level_clues"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, 150, 210, 'medium')",
                [
                    (version, level, SLOTS[slot], day, *_clues(level, slot, day, change))
                    for slot in range(5)
                    for day in range(1, 31)
                ],
            )
        connection.execute(
            "INSERT INTO market.perfect_answers VALUES (%s, %s, %s, 10000000, 'made-up', 2000000)",
            [version, level, made_up_round(level, change).round_id],
        )
    connection.execute("UPDATE market.live SET version = %s, changes = changes + 1", [version])


def add_ai_results(
    connection: psycopg.Connection, version: str, levels: int = 3, change: int = 0
) -> None:
    """Every AI buys one stock on day 1 and keeps it."""
    connection.execute("INSERT INTO market.ai_versions (version) VALUES (%s)", [version])
    for level in range(1, levels + 1):
        game = made_up_round(level, change)
        for number, player in enumerate(AIS):
            days = play_round(game, [[Order(SLOTS[number], "buy", 50)], *[[]] * 28])
            with connection.cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO market.ai_days VALUES (%s, %s, %s, %s, %s, NULL, %s, %s)",
                    [
                        (version, level, player, day, d.status.value, d.portfolio.cash, d.total)
                        for day, d in enumerate(days, start=1)
                    ],
                )
            connection.execute(
                "INSERT INTO market.ai_results VALUES (%s, %s, %s, %s, %s)",
                [version, level, player, game.round_id, days[-1].total],
            )
    connection.execute(
        "UPDATE market.ai_live SET version = %s, changes = changes + 1,"
        " prices = (SELECT version FROM market.live)",
        [version],
    )


def create_market(connection: psycopg.Connection) -> None:
    """Empty tables, like the pipeline makes them."""
    connection.execute(_tables("publish.py"))
    connection.execute(_tables("ai_gate.py"))
