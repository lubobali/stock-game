import csv
from datetime import date
from pathlib import Path

import pytest
from market import rows, weekdays

from stock_prices.clean import BadPriceError
from stock_prices.load import load_prices
from stock_prices.plan import Plan

# Ten real trading days without a holiday.
DAYS = weekdays(10, date(2017, 2, 1))


def plan(first: date = DAYS[0], last: date = DAYS[-1]) -> Plan:
    return Plan(1, 1, first, last, {"AAA": "One", "BBB": "Two"})


def save(folder: Path, *stocks: str, days: list[date] = DAYS) -> None:
    for stock in stocks:
        with (folder / f"{stock}.csv").open("w", newline="") as file:
            table = csv.DictWriter(file, list(rows(days)[0]))
            table.writeheader()
            table.writerows(rows(days))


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
    "dates", [(date(2017, 1, 31), DAYS[-1]), (DAYS[0], date(2017, 2, 15)), (DAYS[1], DAYS[-1])]
)
def test_the_first_and_the_last_day_must_be_the_planned_ones(
    tmp_path: Path, dates: tuple[date, date]
) -> None:
    save(tmp_path, "AAA", "BBB")
    with pytest.raises(BadPriceError, match="first or last day"):
        load_prices(plan(*dates), tmp_path)


def test_a_day_that_is_missing_for_every_stock_is_found(tmp_path: Path) -> None:
    first, last = date(2016, 12, 30), date(2018, 1, 1)
    holidays = 11
    days = [first, *weekdays(260 - holidays), last]
    save(tmp_path, "AAA", "BBB", days=days)
    with pytest.raises(BadPriceError, match="2017 has 249"):
        load_prices(plan(first, last), tmp_path)


def test_a_day_when_the_market_was_closed_is_found(tmp_path: Path) -> None:
    saturday = date(2017, 2, 4)
    days = [saturday if day == date(2017, 2, 6) else day for day in DAYS]
    save(tmp_path, "AAA", "BBB", days=days)
    with pytest.raises(BadPriceError, match="2017-02-04"):
        load_prices(plan(), tmp_path)
