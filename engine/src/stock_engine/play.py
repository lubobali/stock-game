"""Play one day by the trading rules."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum

from stock_engine.errors import BadRoundError
from stock_engine.game_round import GameRound
from stock_engine.limits import MAX_DAYS, MAX_PRICE, MIN_DAYS, check_whole, is_whole
from stock_engine.portfolio import Portfolio


@dataclass(frozen=True, slots=True)
class Order:
    """Buy or sell a number of shares. It is checked when the day is played."""

    stock: str
    side: str
    shares: int


class Status(Enum):
    PLAYED = "played"
    WAITED = "waited"
    BROKEN = "broken"


@dataclass(frozen=True, slots=True)
class DayResult:
    """The portfolio after the day, its total at today's prices, and what happened."""

    portfolio: Portfolio
    total: int
    status: Status
    reason: str | None = None


def play_day(
    portfolio: Portfolio,
    *,
    day: int,
    days: int,
    prices: Mapping[str, int],
    orders: Sequence[Order],
) -> DayResult:
    """Play one day. A broken move is ignored and counts as a wait, with the reason."""
    _check_day(portfolio, day, days, prices)
    if not isinstance(orders, list | tuple):
        raise BadRoundError(f"orders must be a list, and an empty one means wait, got {orders!r}")

    reason = _why_broken(portfolio, day == days, prices, orders)
    if reason is not None:
        status, trades = Status.BROKEN, ()
    else:
        status, trades = (Status.PLAYED if orders else Status.WAITED), tuple(orders)
    after = _trade(portfolio, prices, trades)
    return DayResult(after, after.total(prices), status, reason)


def _check_day(portfolio: Portfolio, day: int, days: int, prices: Mapping[str, int]) -> None:
    check_whole(days, "number of days", MIN_DAYS, MAX_DAYS)
    check_whole(day, "day", 1, days)
    if day != portfolio.next_day:
        raise BadRoundError(f"day {day} can't be played, the next day is {portfolio.next_day}")
    if set(prices) != {held.stock for held in portfolio.holdings}:
        raise BadRoundError("there must be exactly one price for every stock")
    for stock, price in prices.items():
        check_whole(price, f"price of {stock}", 1, MAX_PRICE)


def _why_broken(
    portfolio: Portfolio, last_day: bool, prices: Mapping[str, int], orders: Sequence[Order]
) -> str | None:
    """The first broken rule, or None if the whole move is allowed."""
    if orders and last_day:
        return "there is no trading on the last day"
    seen: set[str] = set()
    cash = portfolio.cash
    for order in orders:
        if not isinstance(order, Order):
            return f"{order!r} is not an order"
        if not isinstance(order.stock, str) or order.stock not in prices:
            return f"unknown stock {order.stock!r}"
        if order.stock in seen:
            return f"{order.stock} is ordered twice"
        seen.add(order.stock)
        if order.side not in ("buy", "sell"):
            return f"an order must be buy or sell, not {order.side!r}"
        if not is_whole(order.shares) or order.shares < 1:
            return f"shares must be a whole number of at least 1, not {order.shares!r}"
        held = portfolio.shares(order.stock)
        if order.side == "sell" and order.shares > held:
            return f"can't sell {order.shares} {order.stock}, only {held} held"
        value = order.shares * prices[order.stock]
        cash += value if order.side == "sell" else -value
    # Sells happen first, so only the cash after all orders matters.
    return f"not enough cash, {-cash} cents short" if cash < 0 else None


def _trade(portfolio: Portfolio, prices: Mapping[str, int], orders: Sequence[Order]) -> Portfolio:
    """Apply orders that are already checked, and move to the next day."""
    by_stock = {order.stock: order for order in orders}
    cash = portfolio.cash
    holdings = []
    for held in portfolio.holdings:
        order = by_stock.get(held.stock)
        if order is None:
            holdings.append(held)
        elif order.side == "sell":
            cash += order.shares * prices[held.stock]
            holdings.append(held.sell(order.shares))
        else:
            cash -= order.shares * prices[held.stock]
            holdings.append(held.buy(order.shares, prices[held.stock]))
    return Portfolio(cash=cash, holdings=tuple(holdings), next_day=portfolio.next_day + 1)


def play_round(game: GameRound, moves: Sequence[Sequence[Order]]) -> tuple[DayResult, ...]:
    """Play all days. There is one move for each day except the last, which only counts."""
    if not isinstance(moves, list | tuple) or len(moves) != game.days - 1:
        raise BadRoundError(f"there must be exactly {game.days - 1} moves, one per trading day")
    now = Portfolio.start(game.stocks, game.start_cash)
    results = []
    for day, orders in enumerate([*moves, []], start=1):
        prices = game.prices_on(day)
        result = play_day(now, day=day, days=game.days, prices=prices, orders=orders)
        results.append(result)
        now = result.portfolio
    return tuple(results)
