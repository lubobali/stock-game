"""What a player did with every stock, on one level or on all finished ones. Money is in cents."""

from itertools import pairwise

import psycopg
from stock_engine.portfolio import Portfolio

from stock_app.position import Position
from stock_app.strict import Strict

STOCKS = """
SELECT slot, stock, name, first_date, last_date FROM market.levels
WHERE version = %s AND level = %s ORDER BY slot
"""


class Traded(Strict):
    """What a player did with one stock. `left` shares count at the price of the last day."""

    name: str
    trades: int
    bought: int
    sold: int
    left: int
    profit: int


class StockScore(Traded):
    levels: int


def all_stocks(connection: psycopg.Connection, finished: list[Position]) -> list[StockScore]:
    """Every stock that was traded, the best one first. A stock can be in more than one level."""
    found: dict[str, dict] = {}
    for done in finished:
        for slot, stock, name, *_ in connection.execute(
            STOCKS, [done.versions.prices, done.level]
        ).fetchall():
            traded = traded_on(done, slot)
            if traded["trades"] == 0:
                continue
            before = found.setdefault(stock, dict.fromkeys(("levels", *traded), 0))
            now = traded | {"levels": 1}
            found[stock] = {"name": name} | {key: before[key] + now[key] for key in now}
    return sorted(
        (StockScore(**score) for score in found.values()), key=lambda s: (-s.profit, s.name)
    )


def traded_on(done: Position, slot: str) -> dict[str, int]:
    """One stock can have one order a day, so the change of the shares is the order."""
    held = [
        portfolio.shares(slot)
        for portfolio in (Portfolio.start(done.round), *(day.portfolio for day in done.days))
    ]
    changes = [after - before for before, after in pairwise(held)]
    prices = [done.round.prices_on(day)[slot] for day in range(1, len(done.days) + 1)]
    paid = sum(shares * price for shares, price in zip(changes, prices, strict=True))
    return {
        "trades": sum(shares != 0 for shares in changes),
        "bought": sum(shares for shares in changes if shares > 0),
        "sold": -sum(shares for shares in changes if shares < 0),
        "left": held[-1],
        "profit": held[-1] * done.round.prices_on(done.day)[slot] - paid,
    }
