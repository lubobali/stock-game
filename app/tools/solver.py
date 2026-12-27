"""Answers the Joker like a player: only with the question and the numbers that the page gets."""

from collections.abc import Sequence
from itertools import pairwise

from stock_app.cards import Card


def solve(question: dict) -> str:
    left = {slot: row for slot, row in question["numbers"].items() if None not in row}
    for place, clue in enumerate(question["clues"]):
        numbers = {slot: row[place] for slot, row in left.items()}
        good = {
            "fell": lambda number, _: number < 0,
            "rose": lambda number, _: number > 0,
            "lowest": lambda number, all_: number == min(all_),
            "highest": lambda number, all_: number == max(all_),
        }[clue["look"]]
        left = {slot: left[slot] for slot in left if good(numbers[slot], numbers.values())}
    [answer] = left
    return answer


def read_card(card: Card) -> list[str]:
    """All stocks that fit. It reads only what is on the card, so not for "diversification"."""
    rows = card.cells
    if card.kind == "price chart":
        assert card.chart
        dots = [card.chart.prices[mark] for mark in card.chart.marks]
        return [slot for slot, row in rows.items() if _ways(row) == _ways(dots)]
    if card.kind in ("percent return", "concentration"):
        return [slot for slot, row in rows.items() if row[2] == max(r[2] for r in rows.values())]
    if card.kind == "volatility":
        size = {slot: abs(today) / usual for slot, (today, usual) in rows.items()}
        return [slot for slot in rows if size[slot] == max(size.values())]
    fits = {
        "bounce": lambda month, week: month < 0 < week,
        "pullback": lambda month, week: week < 0 < month,
        "uptrend": lambda year, month, week, now: now > year and now > month and now > week,
        "52-week low": lambda low, now, week: now / low < 1.08 and week > 0,
        "weekly return": lambda steps, week, now: steps.count(1) >= 3 and now < week,
    }[card.kind]
    return [slot for slot, row in rows.items() if fits(*row)]


def _ways(prices: Sequence[int]) -> list[str]:
    pairs = pairwise(prices)
    return ["up" if b > a else "down" if b < a else "same" for a, b in pairs]
