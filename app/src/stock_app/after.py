"""What the Joker explains after an answer: the real market term, and the numbers behind it.

Our own sentences, about the past only. Python did all the math.
"""

from collections.abc import Callable

from stock_app.cards import Card, Kind
from stock_app.words import dollars, moved, percent

# The same sign as everywhere on the page. The second character is invisible: it keeps the sign and
# its number on one line.
MINUS = "\u2212\u2060"
TERMS: dict[Kind, str] = {
    "price chart": "A **price chart** shows how a price moved over time.",
    "percent return": "**Percent return** is how much your money grew, in percent. "
    "With it you can compare a cheap and an expensive stock.",
    "volatility": "**Volatility** is how much a price usually moves, up or down.",
    "bounce": "A **bounce** is a rise after a fall. Nobody knows if it will continue.",
    "pullback": "A **pullback** is a fall after a rise. Nobody knows if it will continue.",
    "uptrend": "An **uptrend** is a price that climbs over a longer time. It can end on any day.",
    "concentration": "**Concentration** is a lot of your money in one stock. "
    "If this stock falls, it hurts the most.",
    "52-week low": "The **52-week low** is the lowest price of the last 12 months.",
    "diversification": "**Diversification** is money in different kinds of business. "
    "It can lower the risk, but all of them can still fall on the same day.",
    "weekly return": "**Weekly return** is how much a price changed in one week, "
    "all small and big steps together.",
}


def line(card: Card, slot: str, name: str) -> str:
    """What the numbers of the card say about this stock."""
    return LINES[card.kind](card, slot, name)


def _chart(card: Card, slot: str, name: str) -> str:
    quarter, month, now = card.cells[slot]
    return (
        f"{name} {_way(quarter, month)} from {dollars(quarter)} to {dollars(month)},"
        f" then {_way(month, now)} to {dollars(now)}."
    )


def _way(before: int, after: int) -> str:
    return "stayed the same" if before == after else "fell" if after < before else "rose"


def _return(card: Card, slot: str, name: str) -> str:
    """One tenth of a percent of $1,000 is $1."""
    return f"$1,000 in {name} became ${1_000 + card.cells[slot][2]:,}."


def _surprise(card: Card, slot: str, name: str) -> str:
    today, usual = card.cells[slot]
    return f"{name} {moved(today)} today. On a usual day it moves {percent(usual)}."


def _turn(card: Card, slot: str, name: str) -> str:
    month, week = card.cells[slot]
    but = "but" if (month > 0) != (week > 0) else "and"
    return f"{name} {moved(month)} in the last month, {but} {moved(week)} in the last week."


def _trend(card: Card, slot: str, name: str) -> str:
    year, month, week, now = map(dollars, card.cells[slot])
    return (
        f"{name} costs {now} today. It was {year} 1 year ago, {month} 1 month ago"
        f" and {week} 1 week ago."
    )


def _weight(card: Card, slot: str, name: str) -> str:
    whole = card.cells[slot][2]
    return f"You have {dollars(whole)} in {name}. If it falls 10%, you lose {_tenth(whole)}."


def _tenth(cents: int) -> str:
    return dollars((cents + 5) // 10)


def _low(card: Card, slot: str, name: str) -> str:
    low, now, week = card.cells[slot]
    return (
        f"{name} costs {dollars(now)} today, and its lowest price was {dollars(low)}."
        f" It {moved(week)} in the last week."
    )


def _business(card: Card, slot: str, name: str) -> str:
    if slot == card.answer:
        return f"{name} and {card.company} are in the same business."
    return f"{name} is in another business than {card.company}."


def _steps(card: Card, slot: str, name: str) -> str:
    _, week, now = card.cells[slot]
    steps = ", ".join(
        f"{'+' if cents > 0 else MINUS}{dollars(cents)}" for cents in card.moves[slot]
    )
    return (
        f"The last 5 days of {name}: {steps}."
        f" It cost {dollars(week)} 1 week ago, and {dollars(now)} today."
    )


LINES: dict[Kind, Callable[[Card, str, str], str]] = {
    "price chart": _chart,
    "percent return": _return,
    "volatility": _surprise,
    "bounce": _turn,
    "pullback": _turn,
    "uptrend": _trend,
    "concentration": _weight,
    "52-week low": _low,
    "diversification": _business,
    "weekly return": _steps,
}
