"""The perfect answer: the most money anyone could have made in a round.

There are no fees, so at the start of a day only the total matters, not which shares we hold.
More money never hurts later. So we find the best shares for one day, and repeat with the new
total. One day is the unbounded knapsack problem, solved with the usual table.
"""

from dataclasses import dataclass

from stock_engine.errors import BadRoundError
from stock_engine.game_round import GameRound
from stock_engine.limits import check_whole
from stock_engine.play import Order, Status, play_round


@dataclass(frozen=True, slots=True)
class BestPlay:
    """The highest total, and the shares of each stock to hold after every trading day."""

    round_id: str
    limit: int
    total: int
    shares: tuple[tuple[int, ...], ...]


@dataclass(frozen=True, slots=True)
class TooBig:
    """The highest total passes the limit. day is the first day that it does."""

    round_id: str
    limit: int
    day: int


def best_play(game: GameRound) -> BestPlay | TooBig:
    """Find the perfect answer. It stops at once when the total passes the limit."""
    money = game.start_cash
    shares = []
    for day in range(1, game.days):
        today, tomorrow = game.prices[day - 1], game.prices[day]
        held = best_day(money, today, tomorrow)
        for count, now, later in zip(held, today, tomorrow, strict=True):
            money += count * (later - now)
        if money > game.limit:
            return TooBig(game.round_id, game.limit, day + 1)
        shares.append(held)
    return BestPlay(game.round_id, game.limit, money, tuple(shares))


def best_day(money: int, today: tuple[int, ...], tomorrow: tuple[int, ...]) -> tuple[int, ...]:
    """The shares to hold from today to tomorrow for the highest gain.

    The money and prices must come from a checked round.

    If several answers are equally good, the first stock in the list is used first.
    """
    rising = [
        (stock, now, later - now)
        for stock, (now, later) in enumerate(zip(today, tomorrow, strict=True))
        if later > now and now <= money
    ]
    if not rising:
        return (0,) * len(today)

    # gains[cents] is the highest gain when at most that many cents are spent.
    gains = [0] * (money + 1)
    for _, price, gain in rising:
        for cents in range(price, money + 1):
            with_one_more = gains[cents - price] + gain
            if with_one_more > gains[cents]:
                gains[cents] = with_one_more

    # Walk back through the table to see which shares gave the highest gain.
    shares = [0] * len(today)
    left = money
    while gains[left]:
        stock, price = next(
            (stock, price)
            for stock, price, gain in rising
            if price <= left and gains[left - price] + gain == gains[left]
        )
        shares[stock] += 1
        left -= price
    return tuple(shares)


def orders_for(game: GameRound, best: BestPlay) -> list[list[Order]]:
    """One move per trading day. It trades only the difference to the day before.

    The orders are played by the normal rules first. If one is broken, the total is different or
    a day before had more money, the answer is wrong and we stop. This can't show that no better
    answer exists.
    """
    _check_loaded(game, best)
    before = (0,) * len(game.stocks)
    moves = []
    for held in best.shares:
        move = []
        for stock, old, new in zip(game.stocks, before, held, strict=True):
            if new != old:
                move.append(Order(stock, "buy" if new > old else "sell", abs(new - old)))
        moves.append(move)
        before = held
    results = play_round(game, moves)
    if results[-1].total != best.total or any(day.status is Status.BROKEN for day in results):
        raise BadRoundError("the perfect answer doesn't give its own total")
    highest = max(day.total for day in results)
    if highest > game.limit:
        raise BadRoundError("the perfect answer goes over the limit on the way")
    if highest > best.total:
        # Selling everything on that day and waiting would be better.
        raise BadRoundError("the perfect answer had more money before the end")
    return moves


def _check_loaded(game: GameRound, best: BestPlay) -> None:
    """A saved answer must fit this round and this limit, with only whole numbers."""
    if best.round_id != game.round_id:
        raise BadRoundError("the perfect answer is from another round")
    check_whole(best.limit, "limit of the perfect answer", 1)
    if best.limit != game.limit:
        raise BadRoundError("the perfect answer is for another limit")
    check_whole(best.total, "perfect total", 0, game.limit)
    if not isinstance(best.shares, list | tuple) or len(best.shares) != game.days - 1:
        raise BadRoundError("the perfect answer must have shares for every trading day")
    for row in best.shares:
        if not isinstance(row, list | tuple) or len(row) != len(game.stocks):
            raise BadRoundError("the perfect answer must have one number of shares per stock")
        for count in row:
            check_whole(count, "shares", 0)
