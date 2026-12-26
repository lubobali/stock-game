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


def _then(name: str, number: int) -> str:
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


def similar(old: str, then: Facts, stock: str, now: Facts, names: Sequence[str]) -> str:
    """Why this example: the numbers of the question, then and now."""
    return f"{old} {_all(_then, then, names)}. {stock} {_all(_now, now, names)}."


def _all(words: Callable[[str, int], str], facts: Facts, names: Sequence[str]) -> str:
    return " and ".join(words(name, getattr(facts, name)) for name in names)


def checkable(owner: str, facts: Facts, names: Sequence[str]) -> list[Fact]:
    """The same numbers for the check of an AI text. A move of 0 has no number in a sentence."""
    found = []
    for name in names:
        number = getattr(facts, name)
        if name == "busy":
            found.append(Fact(owner, f"{number / 10:.1f}", 0, None))
        elif name == "high":
            found.append(Fact(owner, percent(number), 0, "year"))
        elif name == "calm":
            found.append(Fact(owner, percent(number), 0, "day"))
        elif number:
            found.append(way_of(owner, number, SPAN[name]))
    return found


def way_of(owner: str, tenths: int, time: str) -> Fact:
    return Fact(owner, percent(tenths), 1 if tenths > 0 else -1, time)
