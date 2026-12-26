"""Our own sentences about the seven numbers. They need no AI, and they are always right."""

from collections.abc import Sequence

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
    before = " and ".join(_then(name, getattr(then, name)) for name in names)
    after = " and ".join(_now(name, getattr(now, name)) for name in names)
    return f"{old} {before}. {stock} {after}."
