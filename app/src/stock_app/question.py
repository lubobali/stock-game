"""The Joker's question: which stock is it? It uses only numbers that the page shows today.

It has exactly one right answer, and it says nothing about which stock will win. The answer must
not leave the server before the player has answered.
"""

from collections.abc import Callable, Mapping
from itertools import product
from typing import Literal, NamedTuple

from stock_app import cards
from stock_app.facts import Facts

Kind = Literal["risk", "detective", "portfolio"]
Number = Literal["today", "week", "month", "year", "calm", "high", "busy", "mine"]
Look = Literal["fell", "rose", "lowest", "highest"]
# Only these can fall or rise.
MOVES: tuple[Number, ...] = ("today", "week", "month", "year")
RISKS: tuple[Number, ...] = ("calm", "high", "busy")
# What is asked on which day. If the first kind is not possible, then the next one.
KINDS: dict[int, tuple[Kind, ...]] = {
    1: ("risk", "detective"),
    11: ("detective", "risk"),
    21: ("portfolio", "detective", "risk"),
}
# For the games with cards: these two are one more kind of question there.
TWO_HINTS: tuple[Kind, ...] = ("detective", "risk")
# With fewer own stocks there is nothing to find.
OWN_STOCKS = 3


class Clue(NamedTuple):
    """For example: it fell this week, or it has the lowest daily move."""

    number: Number
    look: Look


class Question(NamedTuple):
    """With two clues, the second one asks about the stocks that are left after the first.

    One of the ten new questions has a `card`, and no clues.
    """

    kind: Kind | cards.Kind
    clues: tuple[Clue, ...]
    answer: str
    card: cards.Card | None = None


class Asked(NamedTuple):
    """A question of a level. `given` is the answer of the player, None while it waits."""

    day: int
    question: Question
    given: str | None


class Mine(NamedTuple):
    """The player's own shares of a stock, and how many cents one share won or lost today."""

    shares: int
    change: int


def ask(
    day: int,
    facts: Mapping[str, Facts],
    mine: Mapping[str, Mine],
    used: Mapping[Clue, int],
    pick: Callable[[int], int],
) -> Question | None:
    """`used` counts the clues of this game: the ones that came least often are next.

    `pick` chooses by chance: from 0 up to the number it gets. None: today every question would
    have two answers. That is possible only if the stocks look the same.
    """
    if day not in KINDS:
        raise ValueError(f"the Joker asks nothing on day {day}")
    return ask_one_of(KINDS[day], facts, mine, used, pick)


def ask_one_of(
    kinds: tuple[Kind, ...],
    facts: Mapping[str, Facts],
    mine: Mapping[str, Mine],
    used: Mapping[Clue, int],
    pick: Callable[[int], int],
) -> Question | None:
    """The first kind that is possible."""
    for kind in kinds:
        if found := _possible(kind, facts, mine):
            seen = [sum(used.get(clue, 0) for clue in question.clues) for question in found]
            fresh = [q for q, count in zip(found, seen, strict=True) if count == min(seen)]
            return fresh[pick(len(fresh))]
    return None


def answer_of(clues: tuple[Clue, ...], facts: Mapping[str, Facts]) -> str | None:
    """The only stock that fits. None if there are more, or if a number is missing."""
    left = set(facts)
    for clue in clues:
        left = _fits(clue, {slot: getattr(facts[slot], clue.number) for slot in facts}, left)
    return left.pop() if len(left) == 1 else None


def _possible(kind: Kind, facts: Mapping[str, Facts], mine: Mapping[str, Mine]) -> list[Question]:
    if kind == "portfolio":
        return _about_mine(mine)
    ways = _risks() if kind == "risk" else _pairs(facts)
    found = ((way, answer_of(way, facts)) for way in ways)
    return [Question(kind, way, answer) for way, answer in found if answer]


def _risks() -> list[tuple[Clue, ...]]:
    return [(Clue(*way),) for way in product(RISKS, ("lowest", "highest"))]


def _pairs(facts: Mapping[str, Facts]) -> list[tuple[Clue, ...]]:
    """First a group, then one stock of it. The second clue alone must not give the answer away.

    So a group is never all five: then the second clue would be enough.
    """
    ways = []
    for first in (Clue(*way) for way in product(MOVES, ("fell", "rose"))):
        group = _fits(first, {slot: getattr(facts[slot], first.number) for slot in facts})
        if len(group) < 2:
            continue
        for second in (Clue(*way) for way in product((*MOVES, *RISKS), ("lowest", "highest"))):
            numbers = {slot: getattr(facts[slot], second.number) for slot in facts}
            if second.number == first.number or None in numbers.values():
                continue
            [*best] = _fits(second, numbers, group)
            if best and not _wrong_word(second, numbers[best[0]]):
                ways.append((first, second))
        ways += [
            (first, Clue(number, look))
            for number, look in product(MOVES, ("fell", "rose"))
            if MOVES.index(number) > MOVES.index(first.number)
        ]
    return [way for way in ways if answer_of(way[1:], facts) != answer_of(way, facts)]


def _wrong_word(clue: Clue, number: int) -> bool:
    """A stock that rose never "fell the most"."""
    return clue.number in MOVES and (number >= 0 if clue.look == "lowest" else number <= 0)


def _fits(clue: Clue, numbers: Mapping[str, int | None], group: set[str] | None = None) -> set[str]:
    """The stocks of the group that fit. None of them if one of the five numbers is missing."""
    if None in numbers.values():
        return set()
    left = {slot: numbers[slot] for slot in (numbers if group is None else group)}
    if clue.look == "fell":
        return {slot for slot, number in left.items() if number < 0}
    if clue.look == "rose":
        return {slot for slot, number in left.items() if number > 0}
    if not left:
        return set()
    edge = min(left.values()) if clue.look == "lowest" else max(left.values())
    return {slot for slot, number in left.items() if number == edge}


def _about_mine(mine: Mapping[str, Mine]) -> list[Question]:
    """Which of my stocks made or cost me the most money today?"""
    money = {slot: own.shares * own.change for slot, own in mine.items() if own.shares > 0}
    if len(money) < OWN_STOCKS:
        return []
    found = []
    for look in ("highest", "lowest"):
        clue = Clue("mine", look)
        fits = _fits(clue, money)
        if len(fits) == 1 and (money[min(fits)] > 0) == (look == "highest") and money[min(fits)]:
            found.append(Question("portfolio", (clue,), fits.pop()))
    return found
