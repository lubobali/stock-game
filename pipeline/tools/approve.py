"""Save the fingerprints of the correct rows, from the answer key on this computer.

approve.py KEY_FOLDER RELEASE_FOLDER APPROVED_FILE

It stops if one row is missing, double or for another engine, and plays all perfect orders again.
The complete history must be exactly the cleaned price files of the release.
The gate accepts only rows with these fingerprints. A fingerprint shows no prices.
"""

import csv
import json
import sys
from collections.abc import Mapping
from pathlib import Path

from stock_prices.clean import Prices, clean
from stock_prices.download import read_file
from stock_prices.market_days import check_market_days

from stock_pipeline.fingerprint import HISTORY
from stock_pipeline.gold import DAYS_BEFORE, DAYS_PLAYED
from stock_pipeline.perfect import SLOTS, Answer, OrderRow, PriceRow, perfect_answers
from stock_pipeline.publish import COLUMNS, Tables, version_of
from stock_pipeline.release import check_folder

LEVEL_COUNTS = (3, 100)
TEXT = {
    *("slot", "stock", "name", "first_date", "last_date", "date"),
    *("risk_word", "round_id", "engine", "side"),
}


def value(column: str, text: str) -> int | str | None:
    if text == "":
        return None
    return text if column in TEXT else int(text)


def read_key(folder: Path, wanted: Mapping[str, tuple[str, ...]] = COLUMNS) -> Tables:
    tables: dict[str, list[tuple]] = {}
    for name, columns in wanted.items():
        with (folder / f"{name}.csv").open(encoding="utf-8", newline="") as lines:
            tables[name] = []
            for number, row in enumerate(csv.DictReader(lines), 2):
                try:
                    tables[name].append(tuple(value(column, row[column]) for column in columns))
                except ValueError:
                    # The value itself stays private.
                    raise SystemExit(f"{name}.csv, line {number} is damaged.") from None
    return tables


def first_levels(tables: Tables, count: int) -> Tables:
    return {name: [row for row in rows if row[0] <= count] for name, rows in tables.items()}


def check_key(tables: Tables, engine: str) -> None:
    levels, days = range(1, max(LEVEL_COUNTS) + 1), range(1 - DAYS_BEFORE, DAYS_PLAYED + 1)
    expected = {
        "levels": [(level, slot) for level in levels for slot in SLOTS],
        "level_prices": [(level, slot, d) for level in levels for slot in SLOTS for d in days],
        "level_clues": [
            (level, slot, d) for level in levels for slot in SLOTS for d in days if d >= 1
        ],
        "perfect_answers": [(level,) for level in levels],
    }
    for name, keys in expected.items():
        if sorted(row[: len(keys[0])] for row in tables[name]) != sorted(keys):
            sys.exit(f"The key doesn't have every row of {name} exactly once.")
    if {row[3] for row in tables["perfect_answers"]} != {engine}:
        sys.exit("The key was made with another engine.")
    prices = [
        PriceRow(level, slot, d, cents) for level, slot, d, _, cents, _ in tables["level_prices"]
    ]
    answers = [Answer(*row) for row in tables["perfect_answers"]]
    orders = [OrderRow(*row) for row in tables["perfect_orders"]]
    again = perfect_answers(prices, engine, answers, orders)
    if again[0] != sorted(answers):
        sys.exit("The key has answers for other prices, or a wrong total.")
    if sorted(again[1], key=repr) != sorted(orders, key=repr):
        sys.exit("The key has orders that don't give the perfect totals.")


def original_prices(release: Path) -> Prices:
    """Cleaned again from the price files, on exactly the days when the market was open."""
    prices = clean({file.stem: read_file(file) for file in (release / "prices").glob("*.csv")})
    check_market_days(prices.days)
    return prices


def check_history(tables: Tables, history: Tables, original: Prices) -> None:
    """Every stock and day once, like in the price files, and the same prices in the levels."""
    expected = [
        (stock, str(day), cents, volume)
        for stock in original.cents
        for day, cents, volume in zip(
            original.days, original.cents[stock], original.volume[stock], strict=True
        )
    ]
    if sorted(history["silver"]) != sorted(expected):
        sys.exit("The history is not the same as the price files.")
    known = {(stock, day): rest for stock, day, *rest in history["silver"]}
    stocks = {(level, slot): stock for level, slot, stock, *_ in tables["levels"]}
    for level, slot, _, day, cents, volume in tables["level_prices"]:
        if known.get((stocks[level, slot], day)) != [cents, volume]:
            sys.exit("The history has another price than a level.")


def main(key: str, release: str, file: str) -> None:
    folder = Path(release)
    engine = check_folder(folder, folder.name)
    tables = read_key(Path(key))
    check_key(tables, engine)
    rows = {str(count): version_of(first_levels(tables, count)) for count in LEVEL_COUNTS}
    history = read_key(Path(key), HISTORY)
    check_history(tables, history, original_prices(folder))
    content = {
        "release": folder.name,
        "rows": rows,
        "history": version_of(history, HISTORY),
    }
    Path(file).write_text(json.dumps(content, indent=2) + "\n")
    print(f"Approved: {', '.join(rows)} levels")


if __name__ == "__main__":
    main(*sys.argv[1:])
