"""Calculate the perfect answers of the real levels and send everything through the gate.

rehearse.py KEY_FOLDER    It uses a temporary database on this computer and prints only counts.
"""

import csv
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import psycopg
from local_postgres import local_postgres

from stock_pipeline.checks import CHECKS
from stock_pipeline.perfect import Answer, OrderRow, PriceRow, perfect_answers
from stock_pipeline.publish import COLUMNS, live_version, publish, set_up

ENGINE = "rehearsal"
WORKERS = 6
TEXT = {"slot", "stock", "name", "first_date", "last_date", "date", "risk_word", "side"}


def read(folder: str, name: str) -> list[tuple[int | str | None, ...]]:
    with (Path(folder) / f"{name}.csv").open(encoding="utf-8", newline="") as lines:
        return [
            tuple(
                None if row[c] == "" else row[c] if c in TEXT else int(row[c])
                for c in COLUMNS[name]
            )
            for row in csv.DictReader(lines)
        ]


def solve(prices: list[PriceRow]) -> tuple[list[Answer], list[OrderRow]]:
    return perfect_answers(prices, ENGINE, [], [])


def main(folder: str) -> None:
    tables = {name: read(folder, name) for name in ("levels", "level_prices", "level_clues")}
    levels: dict[int, list[PriceRow]] = {}
    for level, slot, day, _, cents, _ in tables["level_prices"]:
        levels.setdefault(level, []).append(PriceRow(level, slot, day, cents))
    start = time.perf_counter()
    with ProcessPoolExecutor(WORKERS) as pool:
        parts = list(pool.map(solve, levels.values()))
    print(f"solved {len(parts)} levels in {time.perf_counter() - start:.0f} s")
    answers = [answer for part, _ in parts for answer in part]
    orders = [order for _, part in parts for order in part]

    with (Path(folder) / "perfect_answers.csv").open(encoding="utf-8", newline="") as lines:
        key = {int(row["level"]): int(row["total"]) for row in csv.DictReader(lines)}
    different = sum(key.get(answer.level) != answer.total for answer in answers)
    print(f"totals: {len(answers)} of {len(key)}, {different} different")
    lost = set(orders) ^ {OrderRow(*row) for row in read(folder, "perfect_orders")}
    print(f"orders: {len(orders)}, {len(lost)} different")

    start = time.perf_counter()
    again = perfect_answers([p for rows in levels.values() for p in rows], ENGINE, answers, orders)
    print(f"played the saved orders again in {time.perf_counter() - start:.1f} s")

    tables |= {"perfect_answers": answers, "perfect_orders": orders}
    with (
        tempfile.TemporaryDirectory() as data,
        local_postgres(Path(data) / "data") as settings,
        psycopg.connect(
            host=settings["PGHOST"], user="game", dbname="postgres", autocommit=True
        ) as database,
    ):
        set_up(database)
        start = time.perf_counter()
        version = publish(database, tables, dict.fromkeys(CHECKS, 0), expected=None)
        rows, seconds = sum(map(len, tables.values())), time.perf_counter() - start
        print(f"published {rows} rows in {seconds:.1f} s")
        live = live_version(database) == version
    print(f"live: {live}")
    sys.exit(0 if live and not different and not lost and again == (answers, orders) else 1)


if __name__ == "__main__":
    main(sys.argv[1])
