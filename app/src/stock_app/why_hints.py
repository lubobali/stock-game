"""Why was the answer wrong: the questions with one or two hints, and the one about my stocks."""

from collections.abc import Mapping

from stock_app.joker import Missed, OneClue
from stock_app.why_parts import Fact, WhyWrong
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
    "calm": "moved {} on a normal day",
    "high": "was {} below its yearly high",
    "busy": "was traded {} times as much as usual",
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
    facts = [
        _fact(key, clue.number, missed.numbers[slot][at])
        for key, slot in zip(("A1", "B1"), slots, strict=True)
    ]
    because = [f"Both {_did(one)}." for one in clues[:at]]
    own = [*because]
    if misses:
        because.append(f"{right} {_did(clue)}, but {given} did not.")
        own.append(f"{right} {{A1}}. {given} does not fit, because it {{B1}}.")
    else:
        because.append(f"Of the possible stocks, {right} {_did(clue)}.")
        own.append(f"{right} {{A1}}, and {given} {{B1}}. So {right} {_did(clue)}.")
    tip = TWO_TIP if len(clues) > 1 else HINT_TIPS.get(clue.number, MOVE_TIP)
    return WhyWrong(_question(missed), right, given, facts, because, " ".join(own), tip)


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


def _fact(key: str, kind: str, value: int | None) -> Fact:
    if value is None:
        return Fact(key, "was not one of your stocks", (), True)
    if kind in SIZES:
        size = f"{value / 10:.1f}" if kind == "busy" else percent(value)
        return Fact(key, SIZES[kind], (size,), True)
    if value == 0:
        return Fact(key, f"did not change {SPAN.get(kind, 'today')}", (), True)
    if kind == "mine":
        verb = "made" if value > 0 else "cost"
        return Fact(key, f"{verb} you {{}} today", (dollars(value),), True)
    verb = "rose" if value > 0 else "fell"
    return Fact(key, f"{verb} {{}} {SPAN[kind]}", (percent(value),), True)
