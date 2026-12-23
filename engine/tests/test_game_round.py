"""Bad data must stop the round. It is our mistake, not the player's."""

from typing import Any

import pytest

from stock_engine.errors import BadRoundError
from stock_engine.game_round import GameRound
from stock_engine.limits import DEFAULT_LIMIT, MAX_LIMIT


def make(**changes: object) -> GameRound:
    good: dict[str, Any] = {
        "stocks": ("A", "B"),
        "prices": ((100, 200), (110, 190)),
        "start_cash": 1_000_000,
    }
    return GameRound(**(good | changes))


def flat(stocks: int, days: int, price: int = 100) -> dict[str, Any]:
    names = tuple(f"S{i}" for i in range(stocks))
    return {"stocks": names, "prices": tuple((price,) * stocks for _ in range(days))}


def test_a_good_round_knows_its_days_and_prices() -> None:
    game = make()
    assert game.days == 2
    assert game.limit == 10_000_000
    assert game.prices_on(1) == {"A": 100, "B": 200}
    assert game.prices_on(2) == {"A": 110, "B": 190}


@pytest.mark.parametrize("day", [0, 3, -1])
def test_a_day_outside_the_round_is_refused(day: int) -> None:
    with pytest.raises(BadRoundError, match="day"):
        make().prices_on(day)


@pytest.mark.parametrize(
    "changes",
    [
        flat(1, 2),
        flat(50, 2),
        flat(1, 250),
        flat(1, 2, price=1),
        flat(1, 2, price=1_000_000),
        {"start_cash": 0},
        {"start_cash": 10_000_000},
        {"start_cash": 500, "limit": 500},
        {"start_cash": MAX_LIMIT, "limit": MAX_LIMIT},
    ],
)
def test_the_edge_of_every_limit_is_allowed(changes: dict[str, Any]) -> None:
    make(**changes)


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        (flat(0, 2), "stocks"),
        (flat(51, 2), "stocks"),
        (flat(1, 1), "days"),
        (flat(1, 251), "days"),
        (flat(1, 2, price=0), "price"),
        (flat(1, 2, price=-1), "price"),
        (flat(1, 2, price=1_000_001), "price"),
        ({"start_cash": -1}, "cash"),
        ({"start_cash": 10_000_001}, "cash"),
        ({"start_cash": 501, "limit": 500}, "cash"),
        ({"limit": 0}, "limit"),
        ({"limit": MAX_LIMIT + 1}, "limit"),
    ],
)
def test_one_step_past_every_limit_is_refused(changes: dict[str, Any], reason: str) -> None:
    with pytest.raises(BadRoundError, match=reason):
        make(**changes)


@pytest.mark.parametrize("bad", ["100", 100.0, True, None])
def test_only_real_whole_numbers_are_accepted(bad: object) -> None:
    with pytest.raises(BadRoundError, match="price"):
        make(prices=((100, 200), (bad, 190)))
    with pytest.raises(BadRoundError, match="cash"):
        make(start_cash=bad)
    with pytest.raises(BadRoundError, match="limit"):
        make(limit=bad)


@pytest.mark.parametrize("prices", [((100, 200), (110,)), ((100, 200), (110, 190, 5))])
def test_every_day_needs_one_price_per_stock(prices: object) -> None:
    with pytest.raises(BadRoundError, match="day 2"):
        make(prices=prices)


@pytest.mark.parametrize("row", [{110: 1, 190: 2}, {110, 190}, None, 5, "ab", iter((110, 190))])
def test_every_row_must_be_a_list_in_stock_order(row: object) -> None:
    with pytest.raises(BadRoundError, match="day 2"):
        make(prices=((100, 200), row))


@pytest.mark.parametrize("prices", [None, 5, {1: (100, 200), 2: (110, 190)}, "ab"])
def test_prices_must_be_a_list_of_rows(prices: object) -> None:
    with pytest.raises(BadRoundError, match="prices"):
        make(prices=prices)


@pytest.mark.parametrize("stocks", [None, 5, "AB", {"A", "B"}, {"A": 1, "B": 2}])
def test_stocks_must_be_a_list(stocks: object) -> None:
    with pytest.raises(BadRoundError, match="stocks"):
        make(stocks=stocks)


def test_a_giant_number_is_refused_with_a_short_message() -> None:
    with pytest.raises(BadRoundError, match="price") as error:
        make(prices=((100, 200), (10**5_000, 190)))
    assert len(str(error.value)) < 200


@pytest.mark.parametrize("stocks", [("A", "A"), ("A", ""), ("A", 7)])
def test_stock_names_must_be_different_and_not_empty(stocks: object) -> None:
    with pytest.raises(BadRoundError, match="stock"):
        make(stocks=stocks)


def test_changing_the_callers_lists_later_does_not_change_the_round() -> None:
    rows = [[100, 200], [110, 190]]
    game = make(prices=rows)
    rows[0][0] = 999
    assert game.prices_on(1) == {"A": 100, "B": 200}


def test_the_highest_limit_is_the_one_we_tested() -> None:
    assert (DEFAULT_LIMIT, MAX_LIMIT) == (10_000_000, 20_000_000)
