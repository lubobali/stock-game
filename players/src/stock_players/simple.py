"""Two players without any AI. If an AI can't beat them, we say so."""

import random
from collections.abc import Callable

from stock_engine.play import DayResult, Order, play_day
from stock_engine.portfolio import Portfolio

from stock_players.levels import LAST_DAY, SLOTS, Level

SEED = "stock-game-random-player-1"

Mover = Callable[[Level, int, Portfolio], list[Order]]


def nothing(level: Level, day: int, portfolio: Portfolio) -> list[Order]:
    return []


def random_moves(level: Level, day: int, portfolio: Portfolio) -> list[Order]:
    """For each stock: buy, sell or wait, with a random number of shares that is allowed.

    It goes from A to E, so money from selling E is not used to buy A on the same day.
    """
    dice = random.Random(f"{SEED}/{level.number}/{day}")
    cash, orders = portfolio.cash, []
    for slot in SLOTS:
        side = dice.choice(("wait", "buy", "sell"))
        most = {"wait": 0, "buy": cash // level.cents[day, slot], "sell": portfolio.shares(slot)}
        if not most[side]:
            continue
        shares = dice.randint(1, most[side])
        orders.append(Order(slot, side, shares))
        cash += shares * level.cents[day, slot] * (1 if side == "sell" else -1)
    return orders


def play_simple(level: Level, mover: Mover) -> list[DayResult]:
    game, portfolio, results = level.game(), level.start(), []
    for day in range(1, LAST_DAY + 1):
        orders = mover(level, day, portfolio) if day < LAST_DAY else []
        results.append(play_day(game, portfolio, day=day, orders=orders))
        portfolio = results[-1].portfolio
    return results
