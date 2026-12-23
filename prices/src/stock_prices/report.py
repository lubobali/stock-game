"""Save the perfect totals and show a short summary."""

import csv
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from stock_prices.rounds import Pick
from stock_prices.totals import Answer

COLUMNS = ("round", "stocks", "day_1", "round_id", "limit", "total_cents", "seconds")


def save(
    file: Path, picks: Sequence[Pick], answers: Sequence[Answer], days: Sequence[date]
) -> None:
    """One row per round. The total is empty if the round is too big."""
    with file.open("w", encoding="utf-8", newline="") as lines:
        table = csv.writer(lines)
        table.writerow(COLUMNS)
        for pick, answer in zip(picks, answers, strict=True):
            row = [answer.round_id, answer.limit, answer.total, f"{answer.seconds:.1f}"]
            table.writerow([pick.number, " ".join(pick.stocks), days[pick.day_1], *row])


def middle(totals: Sequence[int]) -> int:
    """The median in whole cents. Half a cent goes up."""
    ordered, half = sorted(totals), len(totals) // 2
    if len(ordered) % 2:
        return ordered[half]
    return (ordered[half - 1] + ordered[half] + 1) // 2


def summary(answers: Sequence[Answer]) -> str:
    totals = [answer.total for answer in answers if answer.total is not None]
    if len(totals) < len(answers):
        # The game rules say what to do: a higher limit once for all rounds.
        raise ValueError(f"{len(answers) - len(totals)} of {len(answers)} rounds are too big")
    low, mid, high = (f"${n / 100:,.2f}" for n in (min(totals), middle(totals), max(totals)))
    return f"{len(totals)} rounds. Lowest {low}, middle {mid}, highest {high}"
