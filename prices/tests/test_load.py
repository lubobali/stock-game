import csv
from datetime import date
from pathlib import Path

import pytest
from market import rows, weekdays

from stock_prices.clean import BadPriceError
from stock_prices.load import load_prices
from stock_prices.plan import Plan

DAYS = weekdays(10)


def plan(first: date = DAYS[0], last: date = DAYS[-1]) -> Plan:
    return Plan(1, 1, first, last, {"AAA": "One", "BBB": "Two"})


def save(folder: Path, *stocks: str) -> None:
    for stock in stocks:
        with (folder / f"{stock}.csv").open("w", newline="") as file:
            table = csv.DictWriter(file, ["Date", "Close", "Volume", "Stock Splits"])
            table.writeheader()
            table.writerows(rows(DAYS))


def test_saved_files_become_checked_prices(tmp_path: Path) -> None:
    save(tmp_path, "BBB", "AAA")
    prices = load_prices(plan(), tmp_path)
    assert prices.days == tuple(DAYS)
    assert list(prices.cents) == ["AAA", "BBB"]


def test_a_missing_file_stops(tmp_path: Path) -> None:
    save(tmp_path, "AAA")
    with pytest.raises(FileNotFoundError, match="BBB"):
        load_prices(plan(), tmp_path)


@pytest.mark.parametrize(
    "dates", [(date(2017, 1, 1), DAYS[-1]), (DAYS[0], date(2017, 1, 14)), (DAYS[1], DAYS[-1])]
)
def test_the_first_and_the_last_day_must_be_the_planned_ones(
    tmp_path: Path, dates: tuple[date, date]
) -> None:
    save(tmp_path, "AAA", "BBB")
    with pytest.raises(BadPriceError, match="first or last day"):
        load_prices(plan(*dates), tmp_path)
