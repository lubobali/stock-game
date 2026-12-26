"""No stocks, no next day: a player who does nothing does not play."""

import psycopg
import pytest
from stock_engine.play import Order
from test_danger_line import price

from stock_app.game import Games
from stock_app.position import Position, RefusedError
from stock_app.rules import FIRST_BUY, PROFIT, why_lost


@pytest.fixture
def market_of_even_prices(market: psycopg.Connection) -> psycopg.Connection:
    """A costs exactly $1.00 on every day, so the sums are easy to see."""
    price(market, 1, 100)
    return market


def where(games: Games) -> Position:
    now = games.position("ana")
    assert now
    return now


def buy(shares: int) -> list[Order]:
    return [Order("A", "buy", shares)]


@pytest.mark.parametrize("orders", [[], buy(1), buy(4_999)])
def test_day_1_needs_5000_dollars_of_stocks(
    games: Games, market_of_even_prices: None, orders: list[Order]
) -> None:
    games.start("ana", 1)
    with pytest.raises(RefusedError, match=r"at least \$5,000"):
        games.play("ana", 1, 1, orders)
    assert (where(games).day, where(games).portfolio.cash) == (1, 1_000_000)


def test_exactly_5000_dollars_is_enough(games: Games, market_of_even_prices: None) -> None:
    games.start("ana", 1)
    assert games.play("ana", 1, 1, buy(FIRST_BUY // 100)).day == 2


def test_two_stocks_count_together(games: Games, market: psycopg.Connection) -> None:
    price(market, 1, 100)
    price(market, 1, 100, slot="B")
    games.start("ana", 1)
    both = [Order("A", "buy", 2_500), Order("B", "buy", 2_500)]
    assert games.play("ana", 1, 1, both).day == 2


def test_nobody_can_skip_from_day_1(games: Games) -> None:
    games.start("ana", 1)
    with pytest.raises(RefusedError, match="No stocks, no game"):
        games.skip("ana", 1, 1)
    assert where(games).day == 1


def test_nobody_can_go_on_after_selling_everything(
    games: Games, market_of_even_prices: None
) -> None:
    games.start("ana", 1)
    games.play("ana", 1, 1, buy(5_000))
    with pytest.raises(RefusedError, match="at least one share"):
        games.play("ana", 1, 2, [Order("A", "sell", 5_000)])
    now = where(games)
    assert (now.day, now.portfolio.cash) == (2, 500_000)


def test_one_share_is_enough_after_day_1(games: Games, market_of_even_prices: None) -> None:
    games.start("ana", 1)
    games.play("ana", 1, 1, buy(5_000))
    games.play("ana", 1, 2, [Order("A", "sell", 4_999)])
    assert games.skip("ana", 1, 3).day == 8


def test_all_can_be_sold_for_another_stock(games: Games, market_of_even_prices: None) -> None:
    games.start("ana", 1)
    games.play("ana", 1, 1, buy(5_000))
    change = [Order("A", "sell", 5_000), Order("B", "buy", 1)]
    assert games.play("ana", 1, 2, change).day == 3


def test_a_level_from_before_this_rule_goes_on(
    games: Games, market_of_even_prices: psycopg.Connection
) -> None:
    """Its first day was a wait. That is not judged again, only today is."""
    games.start("ana", 1)
    market_of_even_prices.execute(
        "INSERT INTO game.days (player, game, level, day, orders) VALUES ('ana', 1, 1, 1, '[]')"
    )
    assert where(games).day == 2
    with pytest.raises(RefusedError, match="at least one share"):
        games.skip("ana", 1, 2)
    assert games.play("ana", 1, 2, buy(1)).day == 3


@pytest.mark.parametrize(("profit", "why"), [(PROFIT, None), (PROFIT - 1, "bots"), (1, "bots")])
def test_a_tiny_profit_does_not_keep_the_heart(profit: int, why: str | None) -> None:
    assert why_lost(1_000_000 + profit, 0) == why
