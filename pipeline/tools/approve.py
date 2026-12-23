"""Save the fingerprints of the correct rows, from the answer key on this computer.

approve.py KEY_FOLDER RELEASE_NAME APPROVED_FILE

The gate accepts only rows with these fingerprints. A fingerprint shows no prices.
"""

import csv
import json
import sys
from pathlib import Path

from stock_pipeline.publish import COLUMNS, Tables, version_of

LEVEL_COUNTS = (3, 100)
TEXT = {
    *("slot", "stock", "name", "first_date", "last_date", "date"),
    *("risk_word", "round_id", "engine", "side"),
}


def value(column: str, text: str) -> int | str | None:
    if text == "":
        return None
    return text if column in TEXT else int(text)


def read_key(folder: Path) -> Tables:
    tables = {}
    for name, columns in COLUMNS.items():
        with (folder / f"{name}.csv").open(encoding="utf-8", newline="") as lines:
            tables[name] = [
                tuple(
                    None if row[c] == "" else row[c] if c in TEXT else int(row[c]) for c in columns
                )
                for row in csv.DictReader(lines)
            ]
    return tables


def first_levels(tables: Tables, count: int) -> Tables:
    return {name: [row for row in rows if row[0] <= count] for name, rows in tables.items()}


def main(key: str, release: str, file: str) -> None:
    tables = read_key(Path(key))
    if {row[0] for row in tables["levels"]} != set(range(1, max(LEVEL_COUNTS) + 1)):
        sys.exit("The key doesn't have all levels.")
    rows = {str(count): version_of(first_levels(tables, count)) for count in LEVEL_COUNTS}
    Path(file).write_text(json.dumps({"release": release, "rows": rows}, indent=2) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
