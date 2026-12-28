"""Which of the fair questions comes next: the type that this player has seen least."""

from collections import Counter
from random import Random

import pytest

from stock_app.cards import WORDS, Card, Kind
from stock_app.choice import FROM_LEVEL, TWO_HINTS, choose

ALL: tuple[Kind, ...] = tuple(WORDS)


def cards(*kinds: Kind, trap: bool = True) -> list[Card]:
    return [Card(kind, WORDS[kind], {}, "A", trap) for kind in kinds]


def first(count: int) -> int:
    return 0


def kinds_of(
    fair: list[Card], here: dict[str, int], before: dict[str, int] | None = None, stage: int = 5
) -> set[str]:
    """All that can come, by chance."""
    found = set()
    for number in range(200):
        card = choose(fair, here, before or {}, stage, Random(number).randrange)
        found.add(card.kind if card else TWO_HINTS)
    return found


def test_the_least_seen_type_of_this_game_comes_first() -> None:
    fair = cards("uptrend", "price chart", "percent return")
    seen = {"uptrend": 1, "price chart": 2, "percent return": 1, TWO_HINTS: 1}
    assert kinds_of(fair, seen) == {"uptrend", "percent return"}


def test_then_the_older_games_decide() -> None:
    fair = cards("uptrend", "price chart")
    before = {"uptrend": 3, "price chart": 1, TWO_HINTS: 9}
    assert kinds_of(fair, {}, before) == {"price chart"}
    # This game is more important than the older ones.
    assert kinds_of(fair, {"price chart": 1, TWO_HINTS: 1}, before) == {"uptrend"}


def test_the_questions_from_before_count_as_the_old_type() -> None:
    fair = cards("uptrend")
    for old in ("risk", "detective"):
        assert kinds_of(fair, {old: 1}) == {"uptrend"}
    # With one uptrend already, the older question is less seen, but not after a "risk".
    assert kinds_of(fair, {"uptrend": 1, "portfolio": 1}) == {TWO_HINTS}
    assert kinds_of(fair, {"uptrend": 1, "risk": 1}) == {"uptrend"}


@pytest.mark.parametrize("kind", ["volatility", "concentration", "52-week low"])
def test_the_harder_ones_come_from_level_3(kind: Kind) -> None:
    fair = cards(kind, "uptrend")
    seen = {"uptrend": 1, TWO_HINTS: 1}
    assert kinds_of(fair, seen, stage=2) == {"uptrend"}
    assert kinds_of(fair, seen, stage=3) == {kind}


def test_all_others_come_from_level_1() -> None:
    assert set(FROM_LEVEL) == {"volatility", "concentration", "52-week low"}
    easy = [kind for kind in ALL if kind not in FROM_LEVEL]
    assert kinds_of(cards(*easy), {}, stage=1) == set(easy)


@pytest.mark.parametrize("stage", [3, 4, 5])
def test_every_kind_can_come_in_every_later_level(stage: int) -> None:
    assert kinds_of(cards(*ALL), {}, stage=stage) == set(ALL)


def test_the_bounce_and_the_pullback_are_one_type() -> None:
    fair = cards("bounce", "pullback", "uptrend")
    assert kinds_of(fair, {"bounce": 1, TWO_HINTS: 1}) == {"uptrend"}
    # Never both in one game, also if this type has its turn again.
    late = {"bounce": 1, "uptrend": 5, TWO_HINTS: 5}
    assert kinds_of(fair, late) == {"bounce"}
    assert kinds_of(cards("pullback"), late | {TWO_HINTS: 9}) == {TWO_HINTS}
    # A bounce in an older game makes the pullback less new.
    seen = {"bounce": 2, "uptrend": 1, TWO_HINTS: 1}
    assert kinds_of(cards("pullback", "uptrend"), {}, seen) == {"uptrend"}
    # In the next game the other one may come.
    assert "pullback" in kinds_of(fair, {}, {"bounce": 1, "uptrend": 1, TWO_HINTS: 1})


def test_a_trap_is_better_but_not_a_must() -> None:
    fair = cards("uptrend", trap=False) + cards("percent return")
    assert kinds_of(fair, {TWO_HINTS: 1}) == {"percent return"}
    assert kinds_of(fair, {TWO_HINTS: 1, "percent return": 1}) == {"uptrend"}


def test_many_cards_of_one_type_have_no_better_chance() -> None:
    """The question about the kinds of business has a card for each other company."""
    fair = cards(*["diversification"] * 9, "uptrend")
    dice = Random(2)
    found = Counter(
        card.kind
        for _ in range(4_000)
        if (card := choose(fair, {TWO_HINTS: 1}, {}, 1, dice.randrange))
    )
    assert 0.9 < found["diversification"] / found["uptrend"] < 1.1


def test_a_new_question_wins_a_tie_with_the_older_one() -> None:
    for seen in ({}, {"uptrend": 2, TWO_HINTS: 2}):
        assert kinds_of(cards("uptrend", trap=False), seen) == {"uptrend"}


def test_without_a_fair_card_the_old_question_comes() -> None:
    assert choose([], {TWO_HINTS: 8}, {}, 1, first) is None


def test_long_games_have_many_types() -> None:
    """With 4 fair kinds each time, 15 questions have 7 types or more. None comes too often."""
    dice = Random(5)
    for _ in range(300):
        here: Counter[str] = Counter()
        for number in range(15):
            fair = cards(*dice.sample(ALL, 4))
            card = choose(fair, here, {}, 1 + number // 3, dice.randrange)
            here[card.kind if card else TWO_HINTS] += 1
        assert len(here) >= 7
        assert max(here.values()) <= 4
        assert not {"bounce", "pullback"} <= set(here)


def test_without_the_older_question_a_new_one_comes_again() -> None:
    fair = cards("uptrend")
    assert choose(fair, {"uptrend": 1}, {}, 1, first) is None
    card = choose(fair, {"uptrend": 1}, {}, 1, first, older=False)
    assert card
    assert card.kind == "uptrend"
    assert choose([], {}, {}, 1, first, older=False) is None
