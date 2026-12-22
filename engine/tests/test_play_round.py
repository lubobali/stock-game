"""A full round is the one-day code, repeated."""

import pytest
from hypothesis import given, settings
from strategies import rounds_with_moves

from stock_engine.errors import BadRoundError
from stock_engine.game_round import GameRound
from stock_engine.play import Order, Status, play_day, play_round
from stock_engine.portfolio import Portfolio

GAME = GameRound(("A", "B"), ((100, 100), (200, 100), (200, 200)), 1_000_000)


def test_switching_stocks_doubles_the_money_twice() -> None:
    moves = [[Order("A", "buy", 10_000)], [Order("A", "sell", 10_000), Order("B", "buy", 20_000)]]
    results = play_round(GAME, moves)
    assert [result.total for result in results] == [1_000_000, 2_000_000, 4_000_000]


def test_shares_bought_the_day_before_the_last_count_at_the_last_price() -> None:
    results = play_round(GAME, [[], [Order("B", "buy", 1)]])
    assert results[-1].total == 1_000_100
    assert results[-1].status is Status.WAITED


@pytest.mark.parametrize("moves", [[], [[]], [[], [], []], None, "ab"])
def test_there_must_be_one_move_for_each_day_except_the_last(moves: object) -> None:
    with pytest.raises(BadRoundError, match="move"):
        play_round(GAME, moves)


def test_a_missing_answer_inside_the_round_is_an_error() -> None:
    with pytest.raises(BadRoundError, match="orders"):
        play_round(GAME, [[], None])


@settings(max_examples=300)
@given(rounds_with_moves())
def test_day_by_day_gives_the_same_as_the_full_round(
    case: tuple[GameRound, list[list[Order]]],
) -> None:
    game, moves = case
    now, one_by_one = Portfolio.start(game.stocks, game.start_cash), []
    for day, orders in enumerate([*moves, []], start=1):
        result = play_day(now, day=day, days=game.days, prices=game.prices_on(day), orders=orders)
        one_by_one.append(result)
        now = result.portfolio
    assert list(play_round(game, moves)) == one_by_one


@settings(max_examples=300)
@given(rounds_with_moves())
def test_future_prices_never_change_earlier_days(
    case: tuple[GameRound, list[list[Order]]],
) -> None:
    game, moves = case
    original = play_round(game, moves)
    for day in range(1, game.days):
        future = tuple(tuple(price + 7 for price in row) for row in game.prices[day:])
        changed = GameRound(game.stocks, game.prices[:day] + future, game.start_cash)
        assert play_round(changed, moves)[:day] == original[:day]
