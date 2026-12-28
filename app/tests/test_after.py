"""What the Joker explains after an answer. The numbers are done by hand here."""

import pytest

from stock_app.after import TERMS, line
from stock_app.card_page import show_card, show_missed_card, show_solved
from stock_app.cards import WORDS, Card, Kind
from stock_app.past import Chart

NAMES = {"A": "Ford", "B": "Nike"}
CELLS: dict[Kind, dict] = {
    "price chart": {"A": (1_000, 900, 1_250), "B": (1_000, 1_000, 900)},
    "percent return": {"A": (5_000, 1_000, 268), "B": (900, -100, -53)},
    "volatility": {"A": (-42, 13), "B": (5, 20)},
    "bounce": {"A": (-80, 30), "B": (-20, -10)},
    "pullback": {"A": (80, -30), "B": (20, 10)},
    "uptrend": {"A": (1_000, 1_100, 1_200, 1_300), "B": (1, 2, 3, 2)},
    "concentration": {"A": (29, 8_636, 250_444), "B": (1, 1_005, 1_005)},
    "52-week low": {"A": (1_000, 1_050, 21), "B": (1_000, 2_000, -21)},
    "diversification": {"A": (), "B": ()},
    "weekly return": {"A": ((1, 1, 1, 1, -1), 4_566, 4_500), "B": ((1, 1, 1, 1, 1), 100, 105)},
}
MOVES = {"A": (10, 20, 5, 4, -105), "B": (1, 1, 1, 1, 1)}
SAID: dict[Kind, tuple[str, str]] = {
    "price chart": (
        "Ford fell from $10.00 to $9.00, then rose to $12.50.",
        "Nike stayed the same from $10.00 to $10.00, then fell to $9.00.",
    ),
    "percent return": ("$1,000 in Ford became $1,268.", "$1,000 in Nike became $947."),
    "volatility": (
        "Ford fell 4.2% today. On a usual day it moves 1.3%.",
        "Nike rose 0.5% today. On a usual day it moves 2.0%.",
    ),
    "bounce": (
        "Ford fell 8.0% in the last month, but rose 3.0% in the last week.",
        "Nike fell 2.0% in the last month, and fell 1.0% in the last week.",
    ),
    "pullback": (
        "Ford rose 8.0% in the last month, but fell 3.0% in the last week.",
        "Nike rose 2.0% in the last month, and rose 1.0% in the last week.",
    ),
    "uptrend": (
        "Ford costs $13.00 today. 1 year ago it was $10.00, 1 month ago $11.00 and 1 week ago"
        " $12.00.",
        "Nike costs $0.02 today. 1 year ago it was $0.01, 1 month ago $0.02 and 1 week ago $0.03.",
    ),
    "concentration": (
        "You have $2,504.44 in Ford. If it falls 10%, you lose $250.44.",
        "You have $10.05 in Nike. If it falls 10%, you lose $1.01.",
    ),
    "52-week low": (
        "Ford costs $10.50 today, and its lowest price was $10.00. It rose 2.1% in the last week.",
        "Nike costs $20.00 today, and its lowest price was $10.00. It fell 2.1% in the last week.",
    ),
    "diversification": (
        "Ford and Coca-Cola are in the same business.",
        "Nike is in another business than Coca-Cola.",
    ),
    "weekly return": (
        "The last 5 days of Ford: +$0.10, +$0.20, +$0.05, +$0.04, \u2212\u2060$1.05."
        " 1 week ago it cost $45.66, and today $45.00.",
        "The last 5 days of Nike: +$0.01, +$0.01, +$0.01, +$0.01, +$0.01."
        " 1 week ago it cost $1.00, and today $1.05.",
    ),
}


def card(kind: Kind) -> Card:
    return Card(kind, WORDS[kind], CELLS[kind], "A", company="Coca-Cola", moves=MOVES)


@pytest.mark.parametrize("kind", WORDS)
def test_the_numbers_of_both_stocks(kind: Kind) -> None:
    assert (line(card(kind), "A", "Ford"), line(card(kind), "B", "Nike")) == SAID[kind]
    missed = show_missed_card(card(kind), "B", NAMES)
    assert missed.lines == list(SAID[kind])
    assert (missed.name, missed.term) == (WORDS[kind].name, TERMS[kind])
    assert show_solved(card(kind), NAMES).lines == [SAID[kind][0]]


@pytest.mark.parametrize("kind", WORDS)
def test_the_term_is_explained_without_a_promise(kind: Kind) -> None:
    text = TERMS[kind].lower()
    assert f"**{WORDS[kind].name.lower()}**" in text
    assert not {"buy", "sell", "should", "will win"} & set(text.replace(".", "").split())


def test_a_flat_chart_can_be_shown() -> None:
    chart = Chart((500, 500, 500), (0, 1, 2))
    shown = show_card(card("price chart")._replace(chart=chart))
    assert shown.chart.line == [0, 0, 0]
