"""What the page gets about a card: before the answer, after a right one, and after a wrong one."""

from collections.abc import Mapping

from stock_app import cards
from stock_app.after import TERMS, line
from stock_app.past import Chart
from stock_app.strict import Strict

# The height of the chart of a question.
HEIGHT = 1000


class Head(Strict):
    title: str
    look: cards.Look


class Line(Strict):
    """Only the form of a price chart, from 0 to 1000. `marks` are the places of its three dots."""

    line: list[int]
    marks: list[int]


class ShownCard(Strict):
    """One of the ten new questions. `cells` has the numbers for the columns, by stock."""

    kind: cards.Kind
    name: str
    question: str
    hint: str
    columns: list[Head]
    cells: dict[str, list[cards.Cell]]
    chart: Line | None


class Solved(Strict):
    """After an answer. `term` explains the name, and `lines` have the numbers of the stocks."""

    name: str
    term: str
    lines: list[str]


class MissedCard(Solved):
    """After a wrong answer. The first line is about the right stock, the second about mine."""

    answer: str
    given: str


def show_card(card: cards.Card) -> ShownCard:
    """Without the answer, and without anything that only the server may know."""
    name, question, hint, columns = card.words
    return ShownCard(
        kind=card.kind,
        name=name,
        question=question,
        hint=hint,
        columns=[Head(title=column.title, look=column.look) for column in columns],
        cells={slot: list(row) for slot, row in card.cells.items()},
        chart=_form(card.chart) if card.chart else None,
    )


def show_solved(card: cards.Card, names: Mapping[str, str]) -> Solved:
    return Solved(**_after(card, names, [card.answer]))


def show_missed_card(card: cards.Card, given: str, names: Mapping[str, str]) -> MissedCard:
    shown = _after(card, names, [card.answer, given])
    return MissedCard(**shown, answer=card.answer, given=given)


def _after(card: cards.Card, names: Mapping[str, str], slots: list[str]) -> dict:
    return {
        "name": card.words.name,
        "term": TERMS[card.kind],
        "lines": [line(card, slot, names[slot]) for slot in slots],
    }


def _form(chart: Chart) -> Line:
    """Without a price, or a player could look for the same number in the table."""
    low, high = min(chart.prices), max(chart.prices)
    line = [HEIGHT * (price - low) // max(1, high - low) for price in chart.prices]
    return Line(line=line, marks=list(chart.marks))
