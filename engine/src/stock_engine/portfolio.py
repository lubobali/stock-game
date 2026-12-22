"""What a player owns: cash, shares, and what was paid for them."""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from stock_engine.errors import BadRoundError
from stock_engine.limits import check_whole


@dataclass(frozen=True, slots=True)
class Holding:
    """The shares of one stock. paid is the exact cost, in cents, of the shares still held."""

    stock: str
    shares: int = 0
    paid: Fraction = Fraction(0)

    def __post_init__(self) -> None:
        check_whole(self.shares, f"shares of {self.stock}", 0)

    def buy(self, shares: int, price: int) -> "Holding":
        return Holding(self.stock, self.shares + shares, self.paid + shares * price)

    def sell(self, shares: int) -> "Holding":
        """Remove shares at the average price paid, so the average doesn't change."""
        left = self.shares - shares
        return Holding(self.stock, left, self.paid * Fraction(left, self.shares))


@dataclass(frozen=True, slots=True)
class Portfolio:
    """A player's cash and shares at the start of next_day. It never changes."""

    cash: int
    holdings: tuple[Holding, ...]
    next_day: int = 1

    def __post_init__(self) -> None:
        check_whole(self.cash, "cash", 0)
        check_whole(self.next_day, "next day", 1)
        if len({held.stock for held in self.holdings}) != len(self.holdings):
            raise BadRoundError("the same stock is held twice")

    @classmethod
    def start(cls, stocks: tuple[str, ...], cash: int) -> "Portfolio":
        """Only cash, before the first day."""
        return cls(cash=cash, holdings=tuple(Holding(stock) for stock in stocks))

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
