"""Play one day by the trading rules."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum

from stock_engine.errors import BadRoundError
from stock_engine.game_round import GameRound
from stock_engine.limits import check_whole, is_whole, short
from stock_engine.portfolio import Portfolio


@dataclass(frozen=True, slots=True)
class Order:
    """Buy or sell a number of shares. It is checked when the day is played.

    Put a player's answer in exactly as it came, even if it is nonsense: then it is a broken move.
    """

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
    game: GameRound, portfolio: Portfolio, *, day: int, orders: Sequence[Order]
) -> DayResult:
    """Play one day. A broken move is ignored and counts as a wait, with the reason.

    The portfolio that comes in never changes, so a person can fix a broken move and play
    the same day again. For an AI, continue from the result: the day is lost.
    """
    _check_day(game, portfolio, day)
    if not isinstance(orders, list | tuple):
        raise BadRoundError(f"orders must be a list, and empty means wait, got {short(orders)}")
    for order in orders:
        if not isinstance(order, Order):
            raise BadRoundError(f"every order must be an Order, got {short(order)}")

    prices = game.prices_on(day)
    reason = _why_broken(portfolio, day == game.days, prices, orders)
    if reason is not None:
        status, trades = Status.BROKEN, ()
    else:
        status, trades = (Status.PLAYED if orders else Status.WAITED), tuple(orders)
    after = _trade(portfolio, prices, trades)
    return DayResult(after, after.total(prices), status, reason)


def _check_day(game: GameRound, portfolio: Portfolio, day: int) -> None:
    if portfolio.round_id != game.round_id:
        raise BadRoundError("the portfolio is from another round")
    check_whole(day, "day", 1, game.days)
    if day != portfolio.next_day:
        raise BadRoundError(f"day {day} can't be played, the next day is {portfolio.next_day}")
    if tuple(held.stock for held in portfolio.holdings) != game.stocks:
        raise BadRoundError("the portfolio has other stocks than the round")


def _why_broken(
    portfolio: Portfolio, last_day: bool, prices: Mapping[str, int], orders: Sequence[Order]
) -> str | None:
    """The first broken rule, or None if the whole move is allowed."""
    if orders and last_day:
        return "there is no trading on the last day"
    seen: set[str] = set()
    for order in orders:
        if not isinstance(order.stock, str) or order.stock not in prices:
            return f"unknown stock {short(order.stock)}"
        if order.stock in seen:
            return f"{order.stock} is ordered twice"
        seen.add(order.stock)
        if order.side not in ("buy", "sell"):
            return f"an order must be buy or sell, not {short(order.side)}"
        if not is_whole(order.shares) or order.shares < 1:
            return f"shares must be a whole number of at least 1, not {short(order.shares)}"
        held = portfolio.shares(order.stock)
        if order.side == "sell" and order.shares > held:
            return f"can't sell {short(order.shares)} {order.stock}, only {held} held"
    cash = _cash_after(portfolio, prices, orders)
    return f"not enough cash, {short(-cash)} cents short" if cash < 0 else None


def _cash_after(portfolio: Portfolio, prices: Mapping[str, int], orders: Sequence[Order]) -> int:
    """Sells happen first, so only the cash after all orders matters."""
    values = {"buy": 0, "sell": 0}
    for order in orders:
        values[order.side] += order.shares * prices[order.stock]
    return portfolio.cash + values["sell"] - values["buy"]


def _trade(portfolio: Portfolio, prices: Mapping[str, int], orders: Sequence[Order]) -> Portfolio:
    """Apply orders that are already checked, and move to the next day."""
    by_stock = {order.stock: order for order in orders}
    holdings = []
    for held in portfolio.holdings:
        order = by_stock.get(held.stock)
        if order is None:
            holdings.append(held)
        elif order.side == "sell":
            holdings.append(held.sell(order.shares))
        else:
            holdings.append(held.buy(order.shares, prices[held.stock]))
    return Portfolio(
        round_id=portfolio.round_id,
        cash=_cash_after(portfolio, prices, orders),
        holdings=tuple(holdings),
        next_day=portfolio.next_day + 1,
    )


def play_round(game: GameRound, moves: Sequence[Sequence[Order]]) -> tuple[DayResult, ...]:
    """Play all days. There is one move for each day except the last, which only counts."""
    if not isinstance(moves, list | tuple) or len(moves) != game.days - 1:
        raise BadRoundError(f"there must be exactly {game.days - 1} moves, one per trading day")
    now = Portfolio.start(game)
    results = []
    for day, orders in enumerate([*moves, []], start=1):
        result = play_day(game, now, day=day, orders=orders)
        results.append(result)
        now = result.portfolio
    return tuple(results)
