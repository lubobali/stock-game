"""Answers the Joker like a player: only with the question and the numbers that the page gets."""

from collections.abc import Sequence
from itertools import pairwise


def solve(question: dict) -> str:
    if "cells" in question:
        [answer] = read_card(question)
        return answer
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


def read_card(question: dict) -> list[str]:
    """All stocks that fit. The page has no numbers for "diversification", so not for this one."""
    kind, rows = question["kind"], question["cells"]
    if kind == "price chart":
        line, marks = question["chart"]["line"], question["chart"]["marks"]
        dots = [line[mark] for mark in marks]
        return [slot for slot, row in rows.items() if _ways(row) == _ways(dots)]
    if kind in ("percent return", "concentration"):
        return [slot for slot, row in rows.items() if row[2] == max(r[2] for r in rows.values())]
    if kind == "volatility":
        size = {slot: abs(today) / usual for slot, (today, usual) in rows.items()}
        return [slot for slot in rows if size[slot] == max(size.values())]
    fits = {
        "bounce": lambda month, week: month < 0 < week,
        "pullback": lambda month, week: week < 0 < month,
        "uptrend": lambda year, month, week, now: now > year and now > month and now > week,
        "52-week low": lambda low, now, week: now / low < 1.08 and week > 0,
        "weekly return": lambda steps, week, now: steps.count(1) >= 3 and now < week,
    }[kind]
    return [slot for slot, row in rows.items() if fits(*row)]


def _ways(prices: Sequence[int]) -> list[str]:
    pairs = pairwise(prices)
    return ["up" if b > a else "down" if b < a else "same" for a, b in pairs]
