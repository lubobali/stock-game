"""Why was the answer wrong: the questions with one or two hints, and the one about my stocks."""

from collections.abc import Mapping

from stock_app.joker import Missed, OneClue
from stock_app.why_parts import Number, WhyWrong
from stock_app.why_tips import HINT_TIPS, MOVE_TIP, TWO_TIP
from stock_app.words import dollars, percent

TIME = {"today": "today", "week": "this week", "month": "this month", "year": "in the last year"}
SPAN = {
    "today": "today",
    "week": "in the last week",
    "month": "in the last month",
    "year": "in the last year",
}
# In the question, and after it.
MOST = {
    ("calm", "lowest"): ("is the calmest", "was the calmest"),
    ("calm", "highest"): ("moves the most on a normal day", "moved the most on a normal day"),
    ("high", "lowest"): (
        "is the closest to its yearly high",
        "was the closest to its yearly high",
    ),
    ("high", "highest"): (
        "is the furthest below its yearly high",
        "was the furthest below its yearly high",
    ),
    ("busy", "lowest"): ("is the quietest today", "was the quietest today"),
    ("busy", "highest"): ("is the busiest today", "was the busiest today"),
    ("mine", "lowest"): ("cost you the most money today",) * 2,
    ("mine", "highest"): ("made you the most money today",) * 2,
}
# These never fall or rise.
SIZES = {
    "calm": "how much {} moved on a normal day",
    "high": "how far {} was below its yearly high",
    "busy": "how many times as much as usual {} was traded today",
}


def why_hints(missed: Missed, names: Mapping[str, str]) -> WhyWrong:
    """The first hint that the stock misses decides, or else the last one."""
    clues, slots = missed.clues, (missed.answer, missed.given)
    right, given = (names[slot] for slot in slots)
    misses = [
        at
        for at, clue in enumerate(clues)
        if not _is_most(clue) and not _fits(clue, missed.numbers[missed.given][at])
    ]
    at = misses[0] if misses else len(clues) - 1
    clue = clues[at]
    values = [missed.numbers[slot][at] for slot in slots]
    lead = [f"Both {_did(one)}." for one in clues[:at]]
    numbers = [
        _number(key, clue.number, value, name)
        for key, value, name in zip(("A1", "B1"), values, (right, given), strict=True)
        if value or (value == 0 and clue.number in SIZES)
    ]
    if misses:
        no = f"{given} does not fit, because it"
        end = f"{no} {_said(clue.number, values[1], '{B1}')}."
        because = [*lead, f"{right} {_did(clue)}, but {given} did not."]
        own = [*lead, f"{right} {_said(clue.number, values[0], '{A1}')}.", end]
    else:
        because = [*lead, f"Of the possible stocks, {right} {_did(clue)}."]
        own = [*lead, _both(clue, values, right, given)]
        if values[1] is not None:
            own.append(f"So {right} {_did(clue)}.")
    tip = TWO_TIP if len(clues) > 1 else HINT_TIPS.get(clue.number, MOVE_TIP)
    return WhyWrong(_question(missed), right, given, numbers, because, " ".join(own), tip)


def _is_most(clue: OneClue) -> bool:
    return clue.look in ("lowest", "highest")


def _fits(clue: OneClue, number: int) -> bool:
    return number < 0 if clue.look == "fell" else number > 0


def _question(missed: Missed) -> str:
    """The same words as on the page (question.js)."""
    first, *rest = missed.clues
    if missed.kind == "portfolio":
        return f"Which of your stocks {_does(first)}?"
    if not rest:
        return f"Which stock {_does(first)}?"
    if _is_most(rest[0]):
        return f"Of the stocks that {_does(first)}, which one {_does(rest[0])}?"
    but = "and" if first.look == rest[0].look else "but"
    return f"Which stock {_does(first)} {but} {_does(rest[0])}?"


def _does(clue: OneClue) -> str:
    if words := MOST.get((clue.number, clue.look)):
        return words[0]
    return _way(clue, TIME[clue.number])


def _did(clue: OneClue) -> str:
    if words := MOST.get((clue.number, clue.look)):
        return words[1]
    return _way(clue, SPAN[clue.number])


def _way(clue: OneClue, time: str) -> str:
    if _is_most(clue):
        return f"{'fell' if clue.look == 'lowest' else 'rose'} the most {time}"
    return f"{clue.look} {time}"


def _number(key: str, kind: str, value: int, name: str) -> Number:
    way = (value > 0) - (value < 0)
    if kind == "mine":
        verb = "made" if way > 0 else "cost"
        return Number(key, dollars(value), f"how much {name} {verb} you today", way, True)
    if kind in SPAN:
        verb = "rose" if way > 0 else "fell"
        return Number(key, percent(value), f"how much {name} {verb} {SPAN[kind]}", way, True)
    size = f"{value / 10:.1f}" if kind == "busy" else percent(value)
    return Number(key, size, SIZES[kind].format(name), 0, True)


def _said(kind: str, value: int | None, key: str) -> str:
    """What one stock did, with the key of its number."""
    if kind == "mine":
        return f"{'cost' if value < 0 else 'made'} you {key} today"
    if value == 0:
        return f"did not change {SPAN[kind]}"
    return f"{'fell' if value < 0 else 'rose'} {key} {SPAN[kind]}"


def _both(clue: OneClue, values: list[int | None], right: str, given: str) -> str:
    """Both stocks in one sentence, so that the player can compare them."""
    kind = clue.number
    if kind == "calm":
        return f"{right} moved {{A1}} on a normal day, and {given} {{B1}}."
    if kind == "high":
        return f"{right} was {{A1}} below its yearly high, and {given} {{B1}}."
    if kind == "busy":
        return f"{right} was traded {{A1}} times as much as usual, and {given} {{B1}} times."
    mine = _said(kind, values[0], "{A1}")
    if values[1] is None:
        return f"{right} {mine}. You had no shares of {given}."
    if values[1] == 0:
        return f"{right} {mine}, and {given} did not change."
    other = _said(kind, values[1], "{B1}").removesuffix(f" {SPAN.get(kind, 'today')}")
    return f"{right} {mine}, and {given} {other}."
