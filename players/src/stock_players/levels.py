"""One level: five stocks called A to E, their prices and clues, and their older prices.

The dates are only here to find the end of a week and a month. The text for an AI has none.
"""

import csv
import json
from dataclasses import dataclass
from datetime import date
from itertools import product
from pathlib import Path
from typing import NamedTuple

from stock_engine.game_round import GameRound
from stock_engine.limits import MAX_PRICE, check_whole
from stock_engine.portfolio import Portfolio
from stock_pipeline.fingerprint import COLUMNS, HISTORY, version_of

from stock_players.past import Past, past_on

SLOTS = ("A", "B", "C", "D", "E")
FIRST_DAY, LAST_DAY = -29, 30  # 30 days before the level, then the 30 days that are played
START_CASH = 1_000_000
RISK_WORDS = ("low", "medium", "high")
# These columns of the answer key are words. All others are whole numbers.
WORDS = {
    *("slot", "stock", "name", "first_date", "last_date", "date"),
    *("risk_word", "round_id", "engine", "side"),
}


class Clue(NamedTuple):
    """Percentages and ratios are in hundredths, prices in cents."""

    trend: int
    low: int
    high: int
    activity: int | None
    risk: int
    risk_word: str


class History(NamedTuple):
    """Every trading day up to day 30. One row for a day, with the price of each stock."""

    days: tuple[date, ...]
    rows: tuple[tuple[int, ...], ...]


@dataclass(frozen=True)
class Level:
    number: int
    cents: dict[tuple[int, str], int]
    clues: dict[tuple[int, str], Clue]
    history: History

    def __post_init__(self) -> None:
        """Every day of every stock is there, and there are only numbers and three fixed words."""
        if self.cents.keys() != set(product(range(FIRST_DAY, LAST_DAY + 1), SLOTS)):
            raise WrongDataError(f"level {self.number} has missing or extra prices")
        if self.clues.keys() != set(product(range(1, LAST_DAY + 1), SLOTS)):
            raise WrongDataError(f"level {self.number} has missing or extra clues")
        last = [
            tuple(self.cents[day, slot] for slot in SLOTS) for day in range(FIRST_DAY, LAST_DAY + 1)
        ]
        if list(self.history.rows[-len(last) :]) != last:
            raise WrongDataError(f"level {self.number} has another history")
        for cents in self.cents.values():
            check_whole(cents, "price", 1, MAX_PRICE)
        for clue in self.clues.values():
            check_whole(clue.trend, "trend", -10_000)
            check_whole(clue.low, "low", 1, MAX_PRICE)
            check_whole(clue.high, "high", clue.low, MAX_PRICE)
            check_whole(clue.risk, "risk", 0)
            if clue.activity is not None:
                check_whole(clue.activity, "activity", 0)
            if clue.risk_word not in RISK_WORDS:
                raise WrongDataError(f"level {self.number} has an unknown risk word")

    def game(self) -> GameRound:
        days = range(1, LAST_DAY + 1)
        prices = tuple(tuple(self.cents[day, slot] for slot in SLOTS) for day in days)
        return GameRound(SLOTS, prices, START_CASH)

    def past(self, day: int) -> Past:
        """All later days are cut off before anything is calculated."""
        if not 1 <= day <= LAST_DAY:
            raise ValueError(f"there is no day {day}")
        end = len(self.history.days) - LAST_DAY + day
        return past_on(self.history.days[:end], self.history.rows[:end], day + 1 - FIRST_DAY)

    def start(self) -> Portfolio:
        return Portfolio.start(self.game())


class WrongDataError(Exception):
    """The level data isn't the approved data."""


def read_levels(key: Path, approved: Path) -> tuple[list[Level], str]:
    """All levels from the answer key on this computer, and the fingerprint of the data.

    The fingerprint is the one that the gate on Databricks accepts. A missing, double or changed
    row gives another one, so nothing is asked with wrong data.
    """
    tables = {name: _rows(key / f"{name}.csv", columns) for name, columns in COLUMNS.items()}
    version = version_of(tables)
    silver = {name: _rows(key / f"{name}.csv", columns) for name, columns in HISTORY.items()}
    history = version_of(silver, HISTORY)
    allowed = json.loads(approved.read_text("utf-8"))
    if version not in allowed["rows"].values() or history != allowed["history"]:
        raise WrongDataError("the levels are not the approved ones")
    numbers = sorted({row[0] for row in tables["levels"]})
    cents: dict[int, dict] = {number: {} for number in numbers}
    clues: dict[int, dict] = {number: {} for number in numbers}
    for level, slot, day, _, price, _ in tables["level_prices"]:
        if day >= FIRST_DAY:
            cents[level][day, slot] = price
    for level, slot, day, *clue in tables["level_clues"]:
        clues[level][day, slot] = Clue(*clue)
    histories = _histories(tables["levels"], silver["silver"])
    levels = [Level(number, cents[number], clues[number], histories[number]) for number in numbers]
    return levels, f"{version} {history}"


def _histories(levels: list[tuple], silver: list[tuple]) -> dict[int, History]:
    prices: dict[str, dict[str, int]] = {}
    for stock, day, cents, _ in silver:
        prices.setdefault(stock, {})[day] = cents
    chosen: dict[int, dict[str, tuple[str, str]]] = {}
    for level, slot, stock, _, _, last in levels:
        chosen.setdefault(level, {})[slot] = stock, last
    found = {}
    for level, by_slot in chosen.items():
        stocks = [by_slot[slot][0] for slot in SLOTS]
        ends = {last for _, last in by_slot.values()}
        calendars = {tuple(sorted(prices[stock])) for stock in stocks}
        if len(ends) != 1 or len(calendars) != 1:
            raise WrongDataError(f"level {level}: the stocks have other trading days")
        days = [day for day in calendars.pop() if day <= min(ends)]
        found[level] = History(
            tuple(map(date.fromisoformat, days)),
            tuple(tuple(prices[stock][day] for stock in stocks) for day in days),
        )
    return found


def _rows(file: Path, columns: tuple[str, ...]) -> list[tuple]:
    with file.open(encoding="utf-8", newline="") as lines:
        rows = []
        for number, row in enumerate(csv.DictReader(lines), 2):
            for column in columns:
                try:
                    row[column] = _value(column, row[column])
                except (KeyError, ValueError, TypeError):
                    # The value itself stays private.
                    raise WrongDataError(f"{file.name}, line {number}, {column}") from None
            rows.append(tuple(row[column] for column in columns))
        return rows


def _value(column: str, text: str) -> int | str | None:
    if text == "":
        return None
    return text if column in WORDS else int(text)
