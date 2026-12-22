"""One round: the stocks, their prices for every day, and the starting cash."""

from dataclasses import dataclass, field
from hashlib import sha256

from stock_engine.errors import BadRoundError
from stock_engine.limits import (
    DEFAULT_LIMIT,
    MAX_DAYS,
    MAX_LIMIT,
    MAX_PRICE,
    MAX_STOCKS,
    MIN_DAYS,
    check_whole,
    short,
)


@dataclass(frozen=True, slots=True)
class GameRound:
    """A checked round. prices has one row per day and one price per stock, in cents.

    round_id is the same for the same stocks, prices and starting cash, and different otherwise.
    It stops us from mixing up two rounds.
    """

    stocks: tuple[str, ...]
    prices: tuple[tuple[int, ...], ...]
    start_cash: int
    limit: int = DEFAULT_LIMIT
    round_id: str = field(init=False, repr=False)

    def __post_init__(self) -> None:
        # Only lists have an order. A set or a dictionary could mix up the prices.
        if not isinstance(self.stocks, list | tuple):
            raise BadRoundError(f"stocks must be a list, got {short(self.stocks)}")
        if not isinstance(self.prices, list | tuple):
            raise BadRoundError(f"prices must be a list of days, got {short(self.prices)}")
        for day, row in enumerate(self.prices, start=1):
            if not isinstance(row, list | tuple):
                raise BadRoundError(f"prices of day {day} must be a list, got {short(row)}")
        # Copy the data, so changing the caller's lists later can't change the round.
        object.__setattr__(self, "stocks", tuple(self.stocks))
        object.__setattr__(self, "prices", tuple(tuple(row) for row in self.prices))
        check_whole(len(self.stocks), "number of stocks", 1, MAX_STOCKS)
        if not all(isinstance(name, str) and name for name in self.stocks):
            raise BadRoundError("every stock needs a name")
        if len(set(self.stocks)) != len(self.stocks):
            raise BadRoundError("the same stock is listed twice")
        check_whole(self.days, "number of days", MIN_DAYS, MAX_DAYS)
        for day, row in enumerate(self.prices, start=1):
            if len(row) != len(self.stocks):
                raise BadRoundError(
                    f"day {day} has {len(row)} prices for {len(self.stocks)} stocks"
                )
            for name, price in zip(self.stocks, row, strict=True):
                check_whole(price, f"price of {name} on day {day}", 1, MAX_PRICE)
        check_whole(self.limit, "limit", 1, MAX_LIMIT)
        check_whole(self.start_cash, "starting cash", 0, self.limit)
        content = repr((self.stocks, self.prices, self.start_cash))
        object.__setattr__(self, "round_id", sha256(content.encode()).hexdigest())

    @property
    def days(self) -> int:
        return len(self.prices)

    def prices_on(self, day: int) -> dict[str, int]:
        """The price of every stock on one day. The first day is 1."""
        check_whole(day, "day", 1, self.days)
        return dict(zip(self.stocks, self.prices[day - 1], strict=True))
