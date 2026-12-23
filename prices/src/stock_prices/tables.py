"""The complete answer key as simple tables. Databricks must get exactly the same rows.

The key holds real prices and future days, so it stays on this computer.
"""

import csv
from collections.abc import Mapping, Sequence
from dataclasses import astuple, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from stock_engine.best import BestPlay, orders_for
from stock_engine.game_round import GameRound

from stock_prices.clean import Prices
from stock_prices.clues import clues_on
from stock_prices.rounds import DAYS_BEFORE, DAYS_PLAYED, SLOTS, Pick


@dataclass(frozen=True)
class Table:
    columns: tuple[str, ...]
    rows: list[tuple[Any, ...]]


def silver(prices: Prices) -> Table:
    rows = [
        (stock, day, cents, volume)
        for stock in sorted(prices.cents)
        for day, cents, volume in zip(
            prices.days, prices.cents[stock], prices.volume[stock], strict=True
        )
    ]
    return Table(("stock", "date", "cents", "volume"), rows)


def levels(picks: Sequence[Pick], names: Mapping[str, str], days: Sequence[date]) -> Table:
    rows = [
        (
            pick.number,
            slot,
            stock,
            names[stock],
            days[pick.day_1],
            days[pick.day_1 + DAYS_PLAYED - 1],
        )
        for pick in picks
        for slot, stock in zip(SLOTS, pick.stocks, strict=True)
    ]
    return Table(("level", "slot", "stock", "name", "first_date", "last_date"), rows)


def level_prices(picks: Sequence[Pick], prices: Prices) -> Table:
    """Day 1 is the first played day. Day 0 is the day before, and day -250 the oldest."""
    rows = []
    for pick in picks:
        for slot, stock in zip(SLOTS, pick.stocks, strict=True):
            for day in range(1 - DAYS_BEFORE, DAYS_PLAYED + 1):
                at = pick.day_1 + day - 1
                cents, volume = prices.cents[stock][at], prices.volume[stock][at]
                rows.append((pick.number, slot, day, prices.days[at], cents, volume))
    return Table(("level", "slot", "day", "date", "cents", "volume"), rows)


def level_clues(picks: Sequence[Pick], prices: Prices) -> Table:
    rows = []
    for pick in picks:
        for slot, stock in zip(SLOTS, pick.stocks, strict=True):
            for day in range(1, DAYS_PLAYED + 1):
                first, end = pick.day_1 + day - 1 - DAYS_BEFORE, pick.day_1 + day
                clues = clues_on(prices.cents[stock][first:end], prices.volume[stock][first:end])
                rows.append((pick.number, slot, day, *astuple(clues)))
    columns = ("level", "slot", "day", "trend", "low", "high", "activity", "risk", "risk_word")
    return Table(columns, rows)


def perfect_orders(
    picks: Sequence[Pick], games: Sequence[GameRound], answers: Sequence[BestPlay]
) -> Table:
    """Every trading day has a row, also a day without an order."""
    rows: list[tuple[Any, ...]] = []
    for pick, game, best in zip(picks, games, answers, strict=True):
        for day, move in enumerate(orders_for(game, best), start=1):
            if not move:
                rows.append((pick.number, day, None, "wait", 0))
            rows += [(pick.number, day, o.stock, o.side, o.shares) for o in move]
    return Table(("level", "day", "slot", "side", "shares"), rows)


def answer_key(
    picks: Sequence[Pick],
    prices: Prices,
    names: Mapping[str, str],
    engine: str,
    games: Sequence[GameRound],
    answers: Sequence[BestPlay],
) -> dict[str, Table]:
    """Everything that Databricks must calculate, with the fingerprint of the engine."""
    totals = [
        (pick.number, best.round_id, best.limit, engine, best.total)
        for pick, best in zip(picks, answers, strict=True)
    ]
    return {
        "silver": silver(prices),
        "levels": levels(picks, names, prices.days),
        "level_prices": level_prices(picks, prices),
        "level_clues": level_clues(picks, prices),
        "perfect_answers": Table(("level", "round_id", "limit", "engine", "total"), totals),
        "perfect_orders": perfect_orders(picks, games, answers),
    }


def write(file: Path, table: Table) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("w", encoding="utf-8", newline="") as lines:
        out = csv.writer(lines, lineterminator="\n")
        out.writerow(table.columns)
        out.writerows(table.rows)
