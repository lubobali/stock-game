"""What a player owns: cash, shares, and what was paid for them."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from fractions import Fraction

from stock_engine.errors import BadRoundError
from stock_engine.game_round import GameRound
from stock_engine.limits import MAX_PRICE, MAX_STOCKS, check_whole, short


@dataclass(frozen=True, slots=True)
class Holding:
    """The shares of one stock. paid is the exact cost, in cents, of the shares still held."""

    stock: str
    shares: int = 0
    paid: Fraction = Fraction(0)

    def __post_init__(self) -> None:
        check_whole(self.shares, f"shares of {self.stock}", 0)
        # Every share cost from 1 cent to the highest price, so no shares means nothing paid.
        lowest, highest = self.shares, self.shares * MAX_PRICE
        if not isinstance(self.paid, Fraction) or not lowest <= self.paid <= highest:
            raise BadRoundError(f"impossible amount paid for {self.stock}: {short(self.paid)}")

    def buy(self, shares: int, price: int) -> "Holding":
        check_whole(shares, "shares to buy", 1)
        return Holding(self.stock, self.shares + shares, self.paid + shares * price)

    def sell(self, shares: int) -> "Holding":
        """Remove shares at the average price paid, so the average doesn't change."""
        check_whole(shares, "shares to sell", 1, self.shares)
        left = self.shares - shares
        return Holding(self.stock, left, self.paid * Fraction(left, self.shares))


@dataclass(frozen=True, slots=True)
class Portfolio:
    """A player's cash and shares at the start of next_day. It never changes.

    It belongs to one round. Two portfolios are equal if they hold the same.
    """

    round_id: str = field(compare=False, repr=False)
    cash: int
    holdings: tuple[Holding, ...]
    next_day: int = 1

    def __post_init__(self) -> None:
        # Copy the list, so changing the caller's list later can't change the portfolio.
        object.__setattr__(self, "holdings", tuple(self.holdings))
        check_whole(len(self.holdings), "number of stocks", 1, MAX_STOCKS)
        check_whole(self.cash, "cash", 0)
        check_whole(self.next_day, "next day", 1)
        if len({held.stock for held in self.holdings}) != len(self.holdings):
            raise BadRoundError("the same stock is held twice")

    @classmethod
    def start(cls, game: GameRound) -> "Portfolio":
        """Only cash, before the first day."""
        return cls(
            round_id=game.round_id,
            cash=game.start_cash,
            holdings=tuple(Holding(stock) for stock in game.stocks),
        )

    def holding(self, stock: str) -> Holding:
        for held in self.holdings:
            if held.stock == stock:
                return held
        raise BadRoundError(f"unknown stock {stock!r}")

    def shares(self, stock: str) -> int:
        return self.holding(stock).shares

    def average_paid(self, stock: str) -> Fraction | None:
        """The exact average price paid, in cents. None if no shares are held."""
        held = self.holding(stock)
        return held.paid / held.shares if held.shares else None

    def total(self, prices: Mapping[str, int]) -> int:
        """Cash plus all shares at today's prices."""
        return self.cash + sum(held.shares * prices[held.stock] for held in self.holdings)
