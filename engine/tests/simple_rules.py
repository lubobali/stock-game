"""The trading rules written a second time, in the plainest way, to check the engine.

This never calls the engine to decide anything. It keeps the average price instead of the
cost, so the same mistake is unlikely in both places.
"""

from dataclasses import dataclass
from fractions import Fraction

from stock_engine.game_round import GameRound
from stock_engine.play import DayResult, Order


@dataclass
class Expected:
    """What must be true after one day."""

    status: str
    cash: int
    shares: list[int]
    averages: list[Fraction | None]
    total: int


def _allowed(
    names: list[str], row: tuple[int, ...], cash: int, shares: list[int], orders: list[Order]
) -> bool:
    if len({order.stock for order in orders}) < len(orders):
        return False
    for order in orders:
        if order.stock not in names or order.shares <= 0:
            return False
        if order.side == "sell":
            here = names.index(order.stock)
            if shares[here] - order.shares < 0:
                return False
            cash += row[here] * order.shares
    for order in orders:
        if order.side == "buy":
            cash -= row[names.index(order.stock)] * order.shares
    return cash >= 0


def expected_days(game: GameRound, moves: list[list[Order]]) -> list[Expected]:
    names = list(game.stocks)
    cash, shares = game.start_cash, [0] * len(names)
    averages: list[Fraction | None] = [None] * len(names)
    days = []
    for number, row in enumerate(game.prices):
        orders = moves[number] if number < len(moves) else []
        status = "waited"
        if orders:
            status = "played" if _allowed(names, row, cash, shares, orders) else "broken"
        for order in orders if status == "played" else []:
            here = names.index(order.stock)
            if order.side == "buy":
                old_cost = (averages[here] or 0) * shares[here]
                shares[here] += order.shares
                averages[here] = (old_cost + Fraction(order.shares * row[here])) / shares[here]
                cash -= order.shares * row[here]
            else:
                shares[here] -= order.shares
                cash += order.shares * row[here]
                if shares[here] == 0:
                    averages[here] = None
        total = cash + sum(count * price for count, price in zip(shares, row, strict=True))
        days.append(Expected(status, cash, list(shares), list(averages), total))
    return days


def assert_same(game: GameRound, results: list[DayResult], expected: list[Expected]) -> None:
    assert len(results) == len(expected)
    for result, want in zip(results, expected, strict=True):
        got = Expected(
            result.status.value,
            result.portfolio.cash,
            [result.portfolio.shares(name) for name in game.stocks],
            [result.portfolio.average_paid(name) for name in game.stocks],
            result.total,
        )
        assert got == want
