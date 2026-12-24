"""One level as an AI may see it: five stocks called A to E, prices and clues, no names or dates."""

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from stock_engine.game_round import GameRound
from stock_engine.portfolio import Portfolio

SLOTS = ("A", "B", "C", "D", "E")
FIRST_DAY, LAST_DAY = -29, 30  # 30 days before the level, then the 30 days that are played
START_CASH = 1_000_000


class Clue(NamedTuple):
    """Percentages and ratios are in hundredths, prices in cents."""

    trend: int
    low: int
    high: int
    activity: int | None
    risk: int
    risk_word: str


@dataclass(frozen=True)
class Level:
    number: int
    cents: dict[tuple[int, str], int]
    clues: dict[tuple[int, str], Clue]

    def game(self) -> GameRound:
        days = range(1, LAST_DAY + 1)
        prices = tuple(tuple(self.cents[day, slot] for slot in SLOTS) for day in days)
        return GameRound(SLOTS, prices, START_CASH)

    def start(self) -> Portfolio:
        return Portfolio.start(self.game())


def read_levels(key: Path, numbers: range) -> list[Level]:
    """From the answer key on this computer. The stock names stay in their own file."""
    cents: dict[int, dict] = {number: {} for number in numbers}
    clues: dict[int, dict] = {number: {} for number in numbers}
    for row in _rows(key / "level_prices.csv"):
        level, day = int(row["level"]), int(row["day"])
        if level in cents and day >= FIRST_DAY:
            cents[level][day, row["slot"]] = int(row["cents"])
    for row in _rows(key / "level_clues.csv"):
        if int(row["level"]) in clues:
            clues[int(row["level"])][int(row["day"]), row["slot"]] = Clue(
                int(row["trend"]),
                int(row["low"]),
                int(row["high"]),
                int(row["activity"]) if row["activity"] else None,
                int(row["risk"]),
                row["risk_word"],
            )
    return [Level(number, cents[number], clues[number]) for number in numbers]


def _rows(file: Path) -> list[dict[str, str]]:
    with file.open(encoding="utf-8", newline="") as lines:
        return list(csv.DictReader(lines))
