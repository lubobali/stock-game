import hashlib
from collections import Counter

import pytest

from stock_prices.rounds import DAYS_BEFORE, DAYS_PLAYED, Pick, pick_rounds

STOCKS = [f"S{n:02}" for n in range(50)]
SIZE = 2_500


def test_the_same_seed_gives_the_same_rounds_on_every_python() -> None:
    picks = pick_rounds(STOCKS, SIZE, seed=7, count=100)
    assert picks == pick_rounds(STOCKS, SIZE, seed=7, count=100)
    text = ";".join(f"{p.number}:{','.join(p.stocks)}:{p.day_1}" for p in picks)
    assert hashlib.sha256(text.encode()).hexdigest()[:16] == "a23e38b55bcf85ad"


def test_another_seed_gives_other_rounds() -> None:
    assert pick_rounds(STOCKS, SIZE, 7, 10) != pick_rounds(STOCKS, SIZE, 8, 10)


def test_more_rounds_never_change_the_first_ones() -> None:
    assert pick_rounds(STOCKS, SIZE, 7, 100)[:20] == pick_rounds(STOCKS, SIZE, 7, 20)


def test_every_round_has_5_different_stocks_and_enough_days() -> None:
    picks = pick_rounds(STOCKS, SIZE, 7, 2_000)
    assert [p.number for p in picks] == list(range(1, 2_001))
    for pick in picks:
        assert len(pick.stocks) == len(set(pick.stocks)) == 5
        assert pick.day_1 >= DAYS_BEFORE
        assert pick.day_1 + DAYS_PLAYED <= SIZE


def test_the_first_and_the_last_possible_day_can_both_be_picked() -> None:
    size = DAYS_BEFORE + DAYS_PLAYED + 1
    assert {p.day_1 for p in pick_rounds(STOCKS, size, 7, 50)} == {DAYS_BEFORE, DAYS_BEFORE + 1}


def test_exactly_enough_days_works_and_one_less_is_refused() -> None:
    size = DAYS_BEFORE + DAYS_PLAYED
    assert pick_rounds(STOCKS, size, 7, 1)[0].day_1 == DAYS_BEFORE
    with pytest.raises(ValueError, match="days"):
        pick_rounds(STOCKS, size - 1, 7, 1)


def test_every_stock_comes_up_in_every_place() -> None:
    places = Counter(
        (p.stocks.index(s), s) for p in pick_rounds(STOCKS, SIZE, 7, 5_000) for s in p.stocks
    )
    assert len(places) == 5 * 50


def test_the_sizes_are_the_ones_in_the_plan() -> None:
    assert (DAYS_BEFORE, DAYS_PLAYED) == (251, 30)
    assert Pick(1, ("A",), 300).day_1 == 300
