"""Calculate the perfect answers of the real levels and send everything through the gate.

rehearse.py KEY_FOLDER APPROVED_FILE

It uses a temporary database on this computer and prints only counts.
"""

import json
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import psycopg
from approve import read_key
from local_postgres import local_postgres

from stock_pipeline.checks import CHECKS
from stock_pipeline.perfect import Answer, OrderRow, PriceRow, perfect_answers
from stock_pipeline.publish import live, publish, set_up

WORKERS = 5


def solve(work: tuple[list[PriceRow], str]) -> tuple[list[Answer], list[OrderRow]]:
    return perfect_answers(*work, [], [])


def main(folder: str, approved_file: str) -> None:
    key = read_key(Path(folder))
    engine = key["perfect_answers"][0][3]
    levels: dict[int, list[PriceRow]] = {}
    for level, slot, day, _, cents, _ in key["level_prices"]:
        levels.setdefault(level, []).append(PriceRow(level, slot, day, cents))
    start = time.perf_counter()
    with ProcessPoolExecutor(WORKERS) as pool:
        parts = list(pool.map(solve, [(rows, engine) for rows in levels.values()]))
    print(f"solved {len(parts)} levels in {time.perf_counter() - start:.0f} s")
    answers = [answer for part, _ in parts for answer in part]
    orders = [order for _, part in parts for order in part]

    prices = [row for rows in levels.values() for row in rows]
    again = perfect_answers(prices, engine, answers, orders)
    same = again == (answers, orders)
    print(f"the saved orders give the same answers again: {same}")
    saved = sorted(Answer(*row) for row in key["perfect_answers"])
    print(f"the answers are the same as in the key: {sorted(answers) == saved}")

    tables = {**key, "perfect_answers": answers, "perfect_orders": orders}
    approved = json.loads(Path(approved_file).read_text("utf-8"))["rows"][str(len(levels))]
    results = [(name, 0) for name in CHECKS]  # compare.py runs the real checks.
    with (
        tempfile.TemporaryDirectory() as data,
        local_postgres(Path(data) / "data") as settings,
        psycopg.connect(
            host=settings["PGHOST"], user="game", dbname="postgres", autocommit=True
        ) as database,
    ):
        set_up(database)
        now = publish(database, tables, results, approved, live(database))
        print(f"the gate accepted {sum(map(len, tables.values()))} rows: {now.version == approved}")
    if not same or sorted(map(repr, orders)) != sorted(
        map(repr, (OrderRow(*row) for row in key["perfect_orders"]))
    ):
        sys.exit("The new answers are not the same as the key.")


if __name__ == "__main__":
    main(*sys.argv[1:])
