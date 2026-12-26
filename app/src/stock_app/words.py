"""Our own sentences about the seven numbers. They need no AI, and they are always right."""

from collections.abc import Callable, Sequence

from stock_app.checked import Fact
from stock_app.facts import Facts

SPAN = {"today": "day", "week": "week", "month": "month", "year": "year"}


def percent(tenths: int) -> str:
    """Without a sign: the word before it says up or down."""
    return f"{abs(tenths) / 10:.1f}%"


def moved(tenths: int) -> str:
    """For example "fell 2.1%"."""
    if tenths == 0:
        return "did not change"
    return f"{'fell' if tenths < 0 else 'rose'} {percent(tenths)}"


def _below(tenths: int) -> str:
    return "at" if tenths == 0 else f"{percent(tenths)} below"


def dollars(cents: int) -> str:
    return f"${abs(cents) / 100:,.2f}"


def then(name: str, number: int | None) -> str:
    """What a stock did on an old day. `mine` is my own money in cents, None without a share."""
    if name == "mine":
        if number is None:
            return "was not one of your stocks"
        return f"{'cost' if number < 0 else 'made'} you {dollars(number)} that day"
    if name in SPAN:
        return f"{moved(number)} that {SPAN[name]}"
    if name == "calm":
        return f"moved {percent(number)} on a normal day"
    if name == "high":
        return f"was {_below(number)} its highest price of a year"
    return f"was traded {number / 10:.1f} times as much as usual"


def _now(name: str, number: int) -> str:
    if name in SPAN:
        return f"{moved(number)} {'today' if name == 'today' else f'this {SPAN[name]}'}"
    if name == "calm":
        return f"moves {percent(number)} on a normal day"
    if name == "high":
        return f"is {_below(number)} its highest price of a year"
    return f"is traded {number / 10:.1f} times as much as usual"


def similar(old: str, old_facts: Facts, stock: str, now: Facts, names: Sequence[str]) -> str:
    """Why this example: the numbers of the question, then and now."""
    return f"{old} {all_of(old_facts, names)}. {stock} {_all(_now, now, names)}."


def all_of(facts: Facts, names: Sequence[str]) -> str:
    """All these numbers of an old day."""
    return _all(then, facts, names)


def _all(words: Callable[[str, int], str], facts: Facts, names: Sequence[str]) -> str:
    return " and ".join(words(name, getattr(facts, name)) for name in names)


def checkable(owner: str, facts: Facts, names: Sequence[str]) -> list[Fact]:
    """The same numbers for the check of an AI text."""
    found = [fact_of(owner, name, getattr(facts, name)) for name in names]
    return [fact for fact in found if fact]


def fact_of(owner: str, name: str, number: int | None) -> Fact | None:
    """None: there is no number to say, for example because nothing changed."""
    if name == "busy" and number is not None:
        return Fact(owner, f"{number / 10:.1f}", 0, None)
    if not number:
        return None
    if name == "mine":
        return Fact(owner, dollars(number), 1 if number > 0 else -1, "day")
    if name in ("high", "calm"):
        return Fact(owner, percent(number), 0, "year" if name == "high" else "day")
    return way_of(owner, number, SPAN[name])


def way_of(owner: str, tenths: int, time: str) -> Fact:
    return Fact(owner, percent(tenths), 1 if tenths > 0 else -1, time)
