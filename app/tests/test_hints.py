"""The hints of the Joker. They are true, and together they fit exactly one stock."""

import random
from itertools import combinations

import psycopg
import pytest
from made_up_market import cents

from stock_app.hints import Hint, Shown, clear_ways, matches, read_shown

# calm, week, today, month, below the high, busy
FIVE = {
    "A": Shown(9, -210, 30, 100, 50, 10),
    "B": Shown(8, 140, 40, 200, 60, 11),
    "C": Shown(19, -320, -50, 300, 70, 12),
    "D": Shown(16, -80, 60, 400, 80, 13),
    "E": Shown(7, 60, -10, 500, 90, 14),
}


def test_the_riddle_of_the_picture() -> None:
    calmest, fell = Hint("calm", "lowest", 3), Hint("week", "fell")
    assert matches(calmest, FIVE) == {"A", "B", "E"}
    assert matches(fell, FIVE) == {"A", "C", "D"}
    assert (fell, calmest) in clear_ways(FIVE, "A")


def test_equal_numbers_at_the_edge_make_no_hint() -> None:
    """The page shows 0.9% for both, so nobody can say which one is calmer."""
    shown = FIVE | {"D": FIVE["D"]._replace(calm=9)}
    assert matches(Hint("calm", "lowest", 3), shown) == set()
    assert matches(Hint("calm", "lowest", 2), shown) == {"B", "E"}


def test_zero_did_not_fall_and_did_not_rise() -> None:
    shown = FIVE | {"A": FIVE["A"]._replace(week=0)}
    assert matches(Hint("week", "fell"), shown) == {"C", "D"}
    assert matches(Hint("week", "rose"), shown) == {"B", "E"}


def test_a_missing_number_is_never_in_a_hint() -> None:
    shown = FIVE | {"C": FIVE["C"]._replace(busy=None)}
    assert matches(Hint("busy", "highest", 2), shown) == set()
    kinds = {hint.kind for slot in shown for way in clear_ways(shown, slot) for hint in way}
    assert "busy" not in kinds
    assert "calm" in kinds


def test_no_hint_is_needed_that_gives_nothing_new() -> None:
    """Five equal stocks can't be told apart, so there is no riddle."""
    assert clear_ways(dict.fromkeys("ABCDE", FIVE["A"]), "A") == []


def _fits(hint: Hint, slot: str, shown: dict[str, Shown]) -> bool:
    """A second way to read a hint, stock by stock: how many are clearly before it?"""
    mine = getattr(shown[slot], hint.kind)
    others = [getattr(shown[other], hint.kind) for other in shown if other != slot]
    if hint.look in ("fell", "rose"):
        return mine < 0 if hint.look == "fell" else mine > 0
    sign = 1 if hint.look == "lowest" else -1
    return sum(sign * other <= sign * mine for other in others) < hint.count


def test_a_second_program_solves_every_riddle() -> None:
    dice = random.Random(7)
    seen = 0
    for _ in range(300):
        shown = {
            slot: Shown(
                *(dice.randrange(5, 25), dice.randrange(-9, 10), dice.randrange(-9, 10)),
                *(dice.randrange(-30, 30), dice.randrange(0, 90), dice.randrange(5, 20)),
            )
            for slot in "ABCDE"
        }
        for winner in shown:
            for way in clear_ways(shown, winner):
                seen += 1
                fits = [{slot for slot in shown if _fits(hint, slot, shown)} for hint in way]
                assert set.intersection(*fits) == {winner}
                assert all(2 <= len(found) <= 4 for found in fits)
                assert len({hint.kind for hint in way}) == len(way)
                # No hint is there for nothing.
                for fewer in combinations(fits, len(fits) - 1):
                    assert set.intersection(*fewer) != {winner}
    assert seen > 1_000


def test_two_hints_come_before_three_and_easy_ones_first() -> None:
    ways = clear_ways(FIVE, "A")
    assert {len(way) for way in ways} == {2}
    assert [hint.kind for hint in ways[0]] == ["week", "calm"]


@pytest.mark.parametrize("day", [1, 11, 21])
def test_the_numbers_are_the_ones_of_that_day(market: psycopg.Connection, day: int) -> None:
    """Every later price changes, and the numbers stay the same."""
    before = read_shown(market, "prices-1", 1, day)
    assert list(before) == ["A", "B", "C", "D", "E"]
    now, yesterday = cents(1, 0, day), cents(1, 0, day - 1)
    assert abs(before["A"].today - 10_000 * (now - yesterday) / yesterday) <= 0.5
    week_ago, high = cents(1, 0, day - 5), max(cents(1, 0, d) for d in range(-60, day + 1))
    assert abs(before["A"].week - 10_000 * (now - week_ago) / week_ago) <= 0.5
    assert abs(before["A"].high - 1_000 * (high - now) / high) <= 0.5
    assert before["A"].calm == 21  # The made-up clue says 2.10% a day.
    assert before["A"].busy == 15
    market.execute("UPDATE market.level_prices SET cents = 2 * cents + day WHERE day > %s", [day])
    market.execute("UPDATE market.level_clues SET risk = 999, high = 1 WHERE day > %s", [day])
    assert read_shown(market, "prices-1", 1, day) == before


def test_an_unknown_level_has_no_numbers(market: psycopg.Connection) -> None:
    with pytest.raises(LookupError):
        read_shown(market, "prices-1", 99, 1)
