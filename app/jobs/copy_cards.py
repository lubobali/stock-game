"""Can the app read this saved card? A broken one would stop its player.

This job checks the app, so it does not use the code of the app.
"""

SLOTS = {*"ABCDE"}
VERSION = 1
STEPS = 5


def wrong_card(question: dict) -> str | None:
    """What is wrong with this card. None: it is fine, or it is an older question."""
    card = question.get("card")
    if card is None:
        return None
    if card.get("version") != VERSION:
        return "has an unknown version"
    if not all(
        isinstance(card.get(one), str) and card[one] for one in ("name", "question", "hint")
    ):
        return "has no words"
    cells, columns = card.get("cells"), card.get("columns")
    if not cells or not cells.keys() <= SLOTS or question["answer"] not in cells:
        return "does not have its stocks"
    if columns is None or not all(_fits(row, columns) for row in cells.values()):
        return "does not have its numbers"
    if {"trap", "about", "company", "moves", "chart"} - card.keys():
        return "is not complete"
    if (question["kind"] == "price chart") != (card["chart"] is not None):
        return "does not fit to its kind"
    return None if card["chart"] is None or _is_chart(card["chart"]) else "has a broken chart"


def _number(one: object) -> bool:
    return isinstance(one, int) and not isinstance(one, bool)


def _fits(row: list, columns: list) -> bool:
    if len(row) != len(columns):
        return False
    return all(
        isinstance(cell, list) and len(cell) == STEPS and {*cell} <= {-1, 0, 1}
        if look == "steps"
        else _number(cell)
        for cell, (_, look) in zip(row, columns, strict=True)
    )


def _is_chart(chart: dict) -> bool:
    prices, marks = chart.get("prices"), chart.get("marks")
    if not prices or not marks or not all(map(_number, [*prices, *marks])):
        return False
    return len(marks) == 3 and marks == sorted({*marks}) and 0 <= marks[0] <= marks[2] < len(prices)
