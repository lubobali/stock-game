"""Which question comes next. The type that this player has seen least comes first."""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence

from stock_app.cards import Card, Kind

# The older question, with one or two hints about the numbers. It is one more type, and it is
# possible on almost every day, so there is always something to ask.
TWO_HINTS = "two hints"
# The harder ones. All others come from level 1.
FROM_LEVEL: dict[Kind, int] = {"volatility": 3, "concentration": 3, "52-week low": 3}
# They are too similar: one type, and never both in one game.
TWINS: dict[str, Kind] = {"bounce": "pullback", "pullback": "bounce"}
TYPES = {"pullback": "bounce", "risk": TWO_HINTS, "detective": TWO_HINTS}


def choose(
    fair: Sequence[Card],
    here: Mapping[str, int],
    before: Mapping[str, int],
    stage: int,
    pick: Callable[[int], int],
    older: bool = True,
) -> Card | None:
    """`here` and `before` count the questions of this game and of the older ones, by kind.

    `pick` chooses by chance: from 0 up to the number it gets. None: it is the turn of the older
    question. If it was seen as often as a new one, the new one comes. `older` is False if that
    question is not possible today.
    """
    cards: dict[str, list[Card]] = {TWO_HINTS: []} if older else {}
    for card in fair:
        if stage >= FROM_LEVEL.get(card.kind, 1) and not here.get(TWINS.get(card.kind, "")):
            cards.setdefault(_type(card.kind), []).append(card)
    now, old = _by_type(here), _by_type(before)
    if not cards:
        return None
    least = min((now[name], old[name]) for name in cards)
    turn = [name for name in cards if cards[name] and (now[name], old[name]) == least]
    if not turn:
        return None
    # If the easy way leads to a wrong stock, the player has to think.
    traps = {name: [card for card in cards[name] if card.trap] for name in turn}
    good = [name for name in turn if traps[name]] or turn
    name = good[pick(len(good))]
    choice = traps[name] or cards[name]
    return choice[pick(len(choice))]


def _type(kind: str) -> str:
    return TYPES.get(kind, kind)


def _by_type(seen: Mapping[str, int]) -> Counter[str]:
    found: Counter[str] = Counter()
    for kind, count in seen.items():
        found[_type(kind)] += count
    return found
