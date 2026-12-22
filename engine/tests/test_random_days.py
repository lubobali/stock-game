"""Things that must be true for any round and any moves, good or bad."""

from copy import deepcopy

import pytest
from hypothesis import event, given, settings
from simple_rules import assert_same, expected_days
from strategies import long_round, rounds_with_moves

from stock_engine.game_round import GameRound
from stock_engine.play import Order, Status, play_day, play_round
from stock_engine.portfolio import Portfolio


@settings(max_examples=500)
@given(rounds_with_moves())
def test_every_day_follows_the_rules(case: tuple[GameRound, list[list[Order]]]) -> None:
    game, moves = case
    now, results = Portfolio.start(game), []
    for day, orders in enumerate([*moves, []], start=1):
        before, saved = now, deepcopy(now)
        result = play_day(game, now, day=day, orders=orders)
        now = result.portfolio
        results.append(result)
        event(result.status.value)
        if result.status is Status.PLAYED and any(order.side == "sell" for order in orders):
            event("sold something")
        assert before == saved, "an old portfolio changed"
        assert result.total == before.total(game.prices_on(day)), "trading changed the total"
    assert_same(game, results, expected_days(game, moves))


@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize("days", [30, 31, 60, 250])
def test_long_rounds_follow_the_rules(seed: int, days: int) -> None:
    game, moves = long_round(seed, days)
    expected = expected_days(game, moves)
    assert {day.status for day in expected} >= {"played", "broken"}
    assert_same(game, list(play_round(game, moves)), expected)
