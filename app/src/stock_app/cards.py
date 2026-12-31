"""The cards of the ten questions: what the player reads. The owner locked every word.

`**` is around the important words. The name on top is the real market term.
"""

from typing import Literal, NamedTuple

from stock_app.past import Chart

Kind = Literal[
    "price chart",
    "percent return",
    "volatility",
    "bounce",
    "pullback",
    "uptrend",
    "concentration",
    "52-week low",
    "diversification",
    "weekly return",
]
# price and gain: cents. percent and size: tenths of a percent, size without + or -.
# steps: 1 for a day up and -1 for a day down.
Look = Literal["price", "gain", "percent", "size", "shares", "steps"]
Cell = int | tuple[int, ...]


class Column(NamedTuple):
    title: str
    look: Look


class Words(NamedTuple):
    name: str
    question: str
    hint: str
    columns: tuple[Column, ...]


class Card(NamedTuple):
    """A question with its answer. `cells` has one number for each column, by stock.

    `trap`: the easy way, for example the highest price, leads to a wrong stock. `about` is the
    company of a question about another one, and `company` its name. `moves` are the last 5 steps
    in cents, for the explanation after the answer.
    """

    kind: Kind
    words: Words
    cells: dict[str, tuple[Cell, ...]]
    answer: str
    trap: bool = True
    chart: Chart | None = None
    about: str | None = None
    company: str | None = None
    moves: dict[str, tuple[int, ...]] | None = None


# Of a saved card. A change of its form needs a new number.
VERSION = 1


def save(card: Card) -> dict:
    """The whole card, so a later change of our words or limits never changes an old question."""
    words = card.words._asdict() | {"columns": [list(column) for column in card.words.columns]}
    return words | {
        "version": VERSION,
        "cells": card.cells,
        "trap": card.trap,
        "chart": card.chart and card.chart._asdict(),
        "about": card.about,
        "company": card.company,
        "moves": card.moves,
    }


def load(kind: Kind, answer: str, saved: dict) -> Card:
    if saved["version"] != VERSION:
        raise ValueError(f"a card of the unknown version {saved['version']}")
    columns = tuple(Column(*column) for column in saved["columns"])
    chart = saved["chart"]
    return Card(
        kind,
        Words(saved["name"], saved["question"], saved["hint"], columns),
        {slot: tuple(_cell(one) for one in row) for slot, row in saved["cells"].items()},
        answer,
        saved["trap"],
        Chart(tuple(chart["prices"]), tuple(chart["marks"])) if chart else None,
        saved["about"],
        saved["company"],
        {slot: tuple(row) for slot, row in saved["moves"].items()} if saved["moves"] else None,
    )


def _cell(saved: int | list[int]) -> Cell:
    return tuple(saved) if isinstance(saved, list) else saved


def _prices(*titles: str) -> tuple[Column, ...]:
    return tuple(Column(title, "price") for title in titles)


MONTH_AND_WEEK = (Column("Last month", "percent"), Column("Last week", "percent"))

WORDS: dict[Kind, Words] = {
    "price chart": Words(
        "Price chart",
        "This chart has **no name**. Which stock is it?",
        "Follow the 3 white dots from left to right. Does the price go up or down each time? "
        "Find the stock that does the same.",
        _prices("3 months ago", "1 month ago", "Today"),
    ),
    "percent return": Words(
        "Percent return",
        "You put **$1,000 in each stock** a month ago. Which one **grew the most in percent**?",
        "You put the same money in every stock, so the price of 1 share is not important.",
        (
            Column("Price today", "price"),
            Column("Last month, 1 share", "gain"),
            Column("Last month, in %", "percent"),
        ),
    ),
    "volatility": Words(
        "Volatility",
        "Which stock **surprised us the most** today?",
        "A surprise is a move much bigger than usual. "
        "A stock that usually moves 1% and today moves 4% is a surprise.",
        (Column("Today", "percent"), Column("On a usual day", "size")),
    ),
    "bounce": Words(
        "Bounce",
        "Which stock had a **bad month**, but a **good last week**?",
        "A stock can fall for a whole month and still go up in the last week.",
        MONTH_AND_WEEK,
    ),
    "pullback": Words(
        "Pullback",
        "Which stock had a **good month**, but a **bad last week**?",
        "A stock can go up for a whole month and still fall in the last week.",
        MONTH_AND_WEEK,
    ),
    "uptrend": Words(
        "Uptrend",
        "Which stock **costs more today** than 1 week, 1 month **and** 1 year ago?",
        "Look at one stock at a time. Today must be the highest of its 4 prices.",
        _prices("1 year ago", "1 month", "1 week", "Today"),
    ),
    "concentration": Words(
        "Concentration",
        "Imagine: tomorrow the price of **one of your stocks falls 10%**. "
        "With which stock would you **lose the most money**?",
        "10% of a lot of money is more than 10% of a little money.",
        (
            Column("Your shares", "shares"),
            Column("Price of 1 share", "price"),
            Column("You have in it", "price"),
        ),
    ),
    "52-week low": Words(
        "52-week low",
        "Which stock's price is **almost at its lowest** of the last 12 months, "
        "but **went up in the last week**?",
        "Two things must be true for the same stock. "
        "Almost means: at most 6% above its lowest price.",
        (*_prices("Lowest, 12 months", "Price today"), Column("Last week", "percent")),
    ),
    # The company is written in later.
    "diversification": Words(
        "Diversification",
        "You own only **{company}**. Bad news hits its **whole industry**. "
        "Which other stock here is **in the same industry**?",
        "Bad news can hurt many companies in the same industry. "
        "Example: when fuel gets expensive, most airlines feel it.",
        (),
    ),
    "weekly return": Words(
        "Weekly return",
        "Which stock **went up on most** of the last 5 days, "
        "but **costs less today** than 1 week ago?",
        "4 small steps up and 1 big fall: the price can still be lower.",
        (Column("Last 5 days", "steps"), *_prices("1 week ago", "Today")),
    ),
}
