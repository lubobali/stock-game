"""Things that must be true for any round and any moves, good or bad."""

from copy import deepcopy

from hypothesis import event, given, settings
from strategies import rounds_with_moves

from stock_engine.game_round import GameRound
from stock_engine.play import Order, Status, play_day
from stock_engine.portfolio import Portfolio


@settings(max_examples=500)
@given(rounds_with_moves())
def test_every_day_follows_the_rules(case: tuple[GameRound, list[list[Order]]]) -> None:
    game, moves = case
    now = Portfolio.start(game.stocks, game.start_cash)
    for day, orders in enumerate([*moves, []], start=1):
        prices = game.prices_on(day)
        before, saved = now, deepcopy(now)
        result = play_day(now, day=day, days=game.days, prices=prices, orders=orders)
        now = result.portfolio
        event(result.status.value)
        if result.status is Status.PLAYED and any(order.side == "sell" for order in orders):
            event("sold something")

        assert now.cash >= 0
        assert all(held.shares >= 0 for held in now.holdings)
        assert before == saved, "an old portfolio changed"
        assert result.total == before.total(prices), "trading changed the total"

        done = [] if result.status is Status.BROKEN else orders
        change = dict.fromkeys(game.stocks, 0)
        for order in done:
            change[order.stock] += order.shares if order.side == "buy" else -order.shares
        for stock in game.stocks:
            assert now.shares(stock) == before.shares(stock) + change[stock]
        assert now.cash == before.cash - sum(change[s] * prices[s] for s in game.stocks)
