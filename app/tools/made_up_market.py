"""Made-up prices and AI results, for the tests and for trying the game without real prices.

The tables are the real ones: their definitions are read from the pipeline's own code.
"""

import ast
from datetime import date, timedelta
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
# How many days before day 1 the history of a level begins: about 4 years, 6 years and 1 year.
HISTORY = {1: 1_050, 2: 1_600, 3: 290}
DAY_1 = date(2020, 1, 15)


def _tables(file: str) -> str:
    """The text of CREATE in this file. The file isn't imported, because it needs Spark."""
    for part in ast.parse((PIPELINE / file).read_text()).body:
        if isinstance(part, ast.Assign) and part.targets[0].id == "CREATE":
            return ast.literal_eval(part.value)
    raise LookupError(f"no tables in {file}")


def date_of(day: int) -> date:
    """Trading days from Monday to Friday. This market has no holidays."""
    weeks, rest = divmod(DAY_1.weekday() + day - 1, 5)
    return DAY_1 + timedelta(7 * weeks + rest - DAY_1.weekday())


def stock(level: int, slot: int) -> str:
    return f"MADE{level}{SLOTS[slot]}"


def cents(level: int, slot: int, day: int, change: int = 0) -> int:
    """Goes up and down in its own way for every stock and level. Never below $10."""
    slow = 0.09 * sin(day / (7 + 2 * slot) + 2 * slot + level)
    fast = 0.02 * sin(day * (1.7 + slot / 3) + level) + 0.012 * sin(day * 4.1 + slot)
    trend = 0.002 * max(day, -60) * (1 - (slot + level) % 3)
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
                "INSERT INTO market.levels VALUES (%s, %s, %s, %s, %s, %s, %s)",
                [version, level, SLOTS[slot], stock(level, slot), name, date_of(1), date_of(30)],
            )
        with connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO market.level_prices VALUES (%s, %s, %s, %s, %s, %s, %s)",
                [
                    (version, level, SLOTS[slot], day, *_row(level, slot, day, change))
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
    _add_history(connection, version, levels, change)
    connection.execute("UPDATE market.live SET version = %s, changes = changes + 1", [version])


def _row(level: int, slot: int, day: int, change: int) -> tuple[date, int, int]:
    """The date, the price and the volume."""
    return date_of(day), cents(level, slot, day, change), 1_000 + 7 * (day % 11) + slot


def _add_history(connection: psycopg.Connection, prices: str, levels: int, change: int) -> None:
    """Every price of every stock, also from after the level."""
    version = f"history of {prices}"
    connection.execute("INSERT INTO market.history_versions (version) VALUES (%s)", [version])
    rows = connection.cursor()
    with rows.copy("COPY market.price_history FROM STDIN") as copy:
        for level in range(1, levels + 1):
            for slot in range(5):
                for day in range(1 - HISTORY.get(level, 290), 61):
                    copy.write_row((version, stock(level, slot), *_row(level, slot, day, change)))
    connection.execute("INSERT INTO market.history_of VALUES (%s, %s)", [prices, version])


def _add_result(connection: psycopg.Connection, *row: str | int) -> None:
    connection.execute("INSERT INTO market.ai_results VALUES (%s, %s, %s, %s, %s)", row)


def add_ai_results(
    connection: psycopg.Connection, version: str, levels: int = 3, change: int = 0
) -> None:
    """Every AI buys one stock on day 1 and keeps it. Two simple players are there to compare."""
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
            _add_result(connection, version, level, player, game.round_id, days[-1].total)
        for name, total in (("Do nothing", START_CASH), ("Random", 987_654 + level)):
            connection.execute(
                "INSERT INTO market.ai_days SELECT %s, %s, %s, day, 'waited', NULL, %s, %s"
                " FROM generate_series(1, 30) AS day",
                [version, level, name, total, total],
            )
        _add_result(connection, version, level, "Do nothing", game.round_id, START_CASH)
        _add_result(connection, version, level, "Random", game.round_id, 987_654 + level)
    connection.execute(
        "UPDATE market.ai_live SET version = %s, changes = changes + 1,"
        " prices = (SELECT version FROM market.live)",
        [version],
    )


def create_market(connection: psycopg.Connection) -> None:
    """Empty tables, like the pipeline makes them."""
    connection.execute(_tables("publish.py"))
    connection.execute(_tables("history.py"))
    connection.execute(_tables("ai_gate.py"))
