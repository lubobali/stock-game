"""One day: every trading rule has a passing test and a rule-breaking test."""

from dataclasses import replace
from fractions import Fraction
from typing import Any

import pytest

from stock_engine.errors import BadRoundError
from stock_engine.game_round import GameRound
from stock_engine.play import DayResult, Order, Status, play_day
from stock_engine.portfolio import Holding, Portfolio

AB = {"A": 500, "B": 200}


def buy(stock: str, shares: int) -> Order:
    return Order(stock, "buy", shares)


def sell(stock: str, shares: int) -> Order:
    return Order(stock, "sell", shares)


def folio(cash: int, a: int = 0, b: int = 0, day: int = 1) -> Portfolio:
    """A portfolio whose shares were bought at 100 cents each."""
    held = (Holding("A", a, Fraction(100 * a)), Holding("B", b, Fraction(100 * b)))
    return Portfolio(round_id=flat(AB).round_id, cash=cash, holdings=held, next_day=day)


def flat(prices: dict[str, int], days: int = 30) -> GameRound:
    """A round with the same prices every day."""
    return GameRound(tuple(prices), (tuple(prices.values()),) * days, 1_000)


def play(
    start: Portfolio, *orders: Order, days: int = 30, prices: dict[str, int] = AB
) -> DayResult:
    game = flat(prices, days)
    start = replace(start, round_id=game.round_id)
    return play_day(game, start, day=start.next_day, orders=orders)


def test_buying_moves_cash_into_shares() -> None:
    result = play(folio(1_100), buy("A", 2))
    assert (result.portfolio.cash, result.portfolio.shares("A")) == (100, 2)
    assert (result.status, result.reason, result.total) == (Status.PLAYED, None, 1_100)
    assert result.portfolio.next_day == 2


def test_waiting_changes_only_the_day() -> None:
    result = play(folio(50, a=1))
    assert result.status is Status.WAITED
    assert result.portfolio == folio(50, a=1, day=2)
    assert result.total == 550


@pytest.mark.parametrize("sell_first", [True, False])
def test_todays_sells_pay_for_todays_buys_in_any_list_order(sell_first: bool) -> None:
    orders = [sell("A", 2), buy("B", 5)]
    result = play(folio(0, a=2), *(orders if sell_first else orders[::-1]))
    assert result.status is Status.PLAYED
    assert result.portfolio.cash == 0
    assert (result.portfolio.shares("A"), result.portfolio.shares("B")) == (0, 5)


def test_all_stocks_can_be_traded_on_one_day() -> None:
    prices = dict.fromkeys("ABCDE", 10)
    start = Portfolio.start(flat(prices))
    result = play(start, *(buy(name, 20) for name in "ABCDE"), prices=prices)
    assert result.portfolio.cash == 0
    assert all(result.portfolio.shares(name) == 20 for name in "ABCDE")


BROKEN: list[tuple[str, list[Any], str]] = [
    ("spends too much after selling", [sell("A", 2), buy("B", 6)], "cash"),
    ("sell and buy the same stock", [sell("A", 2), buy("A", 1), buy("B", 4)], "twice"),
    ("sells more than it has", [sell("A", 3)], "sell"),
    ("sells a stock it bought today", [sell("B", 1), buy("A", 1)], "sell"),
    ("same stock twice", [sell("A", 1), sell("A", 1)], "twice"),
    ("unknown stock", [buy("Z", 1)], "stock"),
    ("stock is not text", [Order(["A"], "buy", 1)], "stock"),
    ("not buy or sell", [Order("A", "hold", 1)], "buy or sell"),
    ("zero shares", [sell("A", 0)], "shares"),
    ("negative shares", [buy("A", -1)], "shares"),
    ("part of a share", [sell("A", 1.0)], "shares"),
    ("text shares", [sell("A", "1")], "shares"),
    ("true is not 1", [sell("A", True)], "shares"),
    ("one bad order after a good one", [sell("A", 1), buy("Z", 1)], "stock"),
]


@pytest.mark.parametrize(
    ("orders", "reason"), [case[1:] for case in BROKEN], ids=[case[0] for case in BROKEN]
)
def test_one_broken_order_cancels_the_whole_move(orders: list[Any], reason: str) -> None:
    result = play(folio(0, a=2), *orders)
    assert result.status is Status.BROKEN
    assert result.reason is not None
    assert reason in result.reason
    assert result.portfolio == folio(0, a=2, day=2)
    assert result.total == 1_000


def test_two_buys_can_each_fit_alone_but_not_together() -> None:
    assert play(folio(600), buy("A", 1)).status is Status.PLAYED
    assert play(folio(600), buy("B", 3)).status is Status.PLAYED
    assert play(folio(600), buy("A", 1), buy("B", 3)).status is Status.BROKEN


def test_four_good_orders_and_one_bad_one_are_all_ignored() -> None:
    prices = dict.fromkeys("ABCDE", 10)
    start = Portfolio.start(flat(prices))
    orders = [buy(name, 1) for name in "ABCD"] + [sell("E", 1)]
    result = play(start, *orders, prices=prices)
    assert result.status is Status.BROKEN
    assert result.portfolio.cash == 1_000
    assert all(result.portfolio.shares(name) == 0 for name in "ABCDE")


def test_day_29_can_trade_and_day_30_only_counts() -> None:
    bought = play(folio(500, day=29), buy("A", 1))
    assert bought.status is Status.PLAYED
    last = play(bought.portfolio, prices={"A": 700, "B": 200})
    assert (last.status, last.total) == (Status.WAITED, 700)
    traded = play(bought.portfolio, sell("A", 1), prices={"A": 700, "B": 200})
    assert traded.status is Status.BROKEN
    assert traded.reason is not None
    assert "last day" in traded.reason
    assert traded.portfolio.shares("A") == 1


@pytest.mark.parametrize("day", [1, 3, 0, 31, True])
def test_a_day_cannot_be_repeated_or_skipped(day: int) -> None:
    with pytest.raises(BadRoundError, match="day"):
        play_day(flat(AB), folio(0, day=2), day=day, orders=[])


def test_nothing_can_be_played_after_the_last_day() -> None:
    end = play(folio(0, day=30)).portfolio
    with pytest.raises(BadRoundError, match="day"):
        play(end)


@pytest.mark.parametrize("orders", [None, "", {}, "wait"])
def test_a_missing_answer_is_an_error_and_not_a_wait(orders: object) -> None:
    with pytest.raises(BadRoundError, match="orders"):
        play_day(flat(AB), folio(0), day=1, orders=orders)


@pytest.mark.parametrize("order", [{"stock": "A", "side": "buy", "shares": 1}, "buy A 1", None])
def test_a_badly_loaded_order_is_our_error_and_not_a_broken_move(order: object) -> None:
    with pytest.raises(BadRoundError, match="Order"):
        play_day(flat(AB), folio(1_000), day=1, orders=[order])


@pytest.mark.parametrize("prices", [{"A": 500}, {"A": 500, "C": 200}, {"B": 200, "A": 500}])
def test_a_portfolio_with_other_stocks_is_refused(prices: dict[str, int]) -> None:
    with pytest.raises(BadRoundError, match="stocks"):
        play(folio(0), prices=prices)


@pytest.mark.parametrize(
    "shares", [10**4_299, 10**5_000, -(10**5_000)], ids=["big", "huge", "minus"]
)
@pytest.mark.parametrize("side", ["buy", "sell"])
def test_a_giant_number_of_shares_is_a_broken_move_with_a_short_reason(
    side: str, shares: int
) -> None:
    result = play(folio(1_000, a=1), Order("A", side, shares))
    assert result.status is Status.BROKEN
    assert result.reason is not None
    assert len(result.reason) < 200


def test_giant_text_from_an_ai_gives_a_short_reason() -> None:
    for order in (buy("Z" * 9_999, 1), Order("A", "x" * 9_999, 1), Order("A", "buy", "9" * 9_999)):
        reason = play(folio(1_000), order).reason
        assert reason is not None
        assert len(reason) < 200


def test_after_a_broken_move_the_same_day_can_be_played_again() -> None:
    start = folio(1_000)
    assert play(start, buy("A", 3)).status is Status.BROKEN
    fixed = play(start, buy("A", 2))
    assert (fixed.status, fixed.portfolio.next_day) == (Status.PLAYED, 2)


def test_skipping_from_day_28_is_two_waits_and_then_the_last_day_counts() -> None:
    now, seen = folio(0, a=1, day=28), []
    while now.next_day <= 30:
        result = play(now)
        seen.append((now.next_day, result.status, result.total))
        now = result.portfolio
    assert seen == [(day, Status.WAITED, 500) for day in (28, 29, 30)]
    with pytest.raises(BadRoundError, match="day"):
        play(now)


def test_four_shares_at_300_cost_1200() -> None:
    bought = play(folio(2_000), buy("A", 4), prices={"A": 300, "B": 1}).portfolio
    assert (bought.cash, bought.holding("A").paid) == (800, 1_200)


def test_a_bad_portfolio_is_refused() -> None:
    with pytest.raises(BadRoundError, match="cash"):
        folio(-1)
    with pytest.raises(BadRoundError, match="shares"):
        folio(0, a=-1)
    with pytest.raises(BadRoundError, match="twice"):
        Portfolio(round_id="r", cash=0, holdings=(Holding("A"), Holding("A")))
    for count in (0, 51):
        with pytest.raises(BadRoundError, match="stocks"):
            Portfolio(round_id="r", cash=0, holdings=tuple(Holding(f"S{i}") for i in range(count)))


@pytest.mark.parametrize(
    ("shares", "paid"),
    [
        (1, Fraction(-100)),
        (0, Fraction(1)),
        (2, Fraction(1)),
        (1, Fraction(1_000_001)),
        (2, 200),
        (2, 200.0),
    ],
)
def test_an_impossible_cost_is_refused(shares: int, paid: object) -> None:
    with pytest.raises(BadRoundError, match="paid"):
        Holding("A", shares, paid)


@pytest.mark.parametrize("shares", [-1, 0, 3, True])
def test_a_holding_cannot_sell_what_it_does_not_have(shares: int) -> None:
    with pytest.raises(BadRoundError, match="shares"):
        Holding("A", 2, Fraction(200)).sell(shares)


@pytest.mark.parametrize("shares", [-1, 0, True])
def test_a_holding_cannot_buy_less_than_one_share(shares: int) -> None:
    with pytest.raises(BadRoundError, match="shares"):
        Holding("A", 2, Fraction(200)).buy(shares, 100)


def test_changing_the_callers_list_later_does_not_change_the_portfolio() -> None:
    held = [Holding("A")]
    start = Portfolio(round_id="r", cash=0, holdings=held)
    held.clear()
    assert start.shares("A") == 0


def test_the_average_price_is_exact_and_a_sale_does_not_change_it() -> None:
    day1 = play(folio(1_000), buy("A", 1), prices={"A": 100, "B": 1}).portfolio
    day2 = play(day1, buy("A", 1), prices={"A": 101, "B": 1}).portfolio
    assert day2.average_paid("A") == Fraction(201, 2)
    day3 = play(day2, sell("A", 1), prices={"A": 103, "B": 1}).portfolio
    assert day3.average_paid("A") == Fraction(201, 2)
    day4 = play(day3, buy("A", 1), prices={"A": 100, "B": 1})
    assert day4.portfolio.average_paid("A") == Fraction(401, 4)
    assert day4.total == 1_002


def test_selling_everything_resets_the_average_price() -> None:
    sold = play(folio(0, a=2), sell("A", 2)).portfolio
    assert sold.average_paid("A") is None
    again = play(sold, buy("A", 1), prices={"A": 700, "B": 1}).portfolio
    assert again.average_paid("A") == 700


def test_the_old_portfolio_never_changes() -> None:
    start = folio(1_000, a=2)
    play(start, sell("A", 1), buy("B", 3))
    assert start == folio(1_000, a=2)


def test_one_cent_short_breaks_the_move_and_exactly_enough_does_not() -> None:
    assert play(folio(999), buy("A", 2)).status is Status.BROKEN
    assert play(folio(1_000), buy("A", 2)).status is Status.PLAYED
    assert play(folio(199, a=1), sell("A", 1), buy("B", 3)).status is Status.PLAYED
    assert play(folio(99, a=1), sell("A", 1), buy("B", 3)).status is Status.BROKEN


@pytest.mark.parametrize("days", [2, 29, 30, 31, 250])
def test_only_the_last_day_of_any_round_length_is_closed(days: int) -> None:
    for day in range(1, days + 1):
        result = play(folio(0, a=1, day=day), sell("A", 1), days=days)
        assert result.status is (Status.BROKEN if day == days else Status.PLAYED)


@pytest.mark.parametrize(
    "other",
    [
        GameRound(("A",), ((10,), (10,)), 10),
        GameRound(("A",), ((1,), (10,)), 10),
        GameRound(("A",), ((1,), (1,), (1,)), 10),
        GameRound(("A",), ((1,), (1,)), 11),
    ],
    ids=["other prices", "one other price", "longer", "other cash"],
)
def test_a_portfolio_from_another_round_is_refused(other: GameRound) -> None:
    first = GameRound(("A",), ((1,), (1,)), 10)
    bought = play_day(first, Portfolio.start(first), day=1, orders=[buy("A", 10)]).portfolio
    with pytest.raises(BadRoundError, match="another round"):
        play_day(other, bought, day=2, orders=[])
    same_again = GameRound(("A",), ((1,), (1,)), 10)
    assert play_day(same_again, bought, day=2, orders=[]).total == 10


def test_the_reason_says_exactly_how_much_is_missing() -> None:
    assert play(folio(999), buy("A", 2)).reason == "not enough cash, 1 cents short"


def test_an_unknown_stock_has_no_shares_to_show() -> None:
    with pytest.raises(BadRoundError, match="unknown stock 'Z'"):
        folio(0, a=1).shares("Z")
