"""Try every legal way to play a tiny round. Slow on purpose, and it knows only the rules.

It never imports the solver and never assumes that only the total matters, so it can catch
a mistake in that idea too.
"""

from itertools import product


def highest_totals(prices: tuple[tuple[int, ...], ...], start_cash: int) -> list[int]:
    """The highest total that anyone can have on each day, at that day's prices."""
    nothing = (0,) * len(prices[0])
    reachable = {(start_cash, nothing)}
    highest = []
    for number, row in enumerate(prices, start=1):
        highest.append(max(_worth(cash, shares, row) for cash, shares in reachable))
        if number < len(prices):  # there is no trading on the last day
            reachable = {after for before in reachable for after in _every_move(before, row)}
    return highest


def _worth(cash: int, shares: tuple[int, ...], row: tuple[int, ...]) -> int:
    return cash + sum(count * price for count, price in zip(shares, row, strict=True))


def _every_move(
    before: tuple[int, tuple[int, ...]], row: tuple[int, ...]
) -> set[tuple[int, tuple[int, ...]]]:
    """Every (cash, shares) after one day. Selling comes first, so only the final cash counts."""
    cash, shares = before
    most = _worth(cash, shares, row)
    choices = [range(-held, most // price + 1) for held, price in zip(shares, row, strict=True)]
    after = set()
    for changes in product(*choices):
        left = cash - sum(change * price for change, price in zip(changes, row, strict=True))
        if left >= 0:
            after.add((left, tuple(h + c for h, c in zip(shares, changes, strict=True))))
    return after
