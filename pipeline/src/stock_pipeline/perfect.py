"""The perfect answer of every level, calculated by the game's own engine.

The stocks are called A to E here, so no message can show a real name.
"""

from collections import defaultdict
from collections.abc import Iterable
from typing import NamedTuple

from stock_engine.best import BestPlay, best_play, orders_for
from stock_engine.errors import BadRoundError
from stock_engine.game_round import GameRound

from stock_pipeline.gold import DAYS_PLAYED

START_CASH = 1_000_000
SLOTS = ("A", "B", "C", "D", "E")


class PriceRow(NamedTuple):
    level: int
    slot: str
    day: int
    cents: int


class Answer(NamedTuple):
    level: int
    round_id: str
    limit: int
    engine: str
    total: int


class OrderRow(NamedTuple):
    """A day without an order has one row too: wait, with 0 shares and no slot."""

    level: int
    day: int
    slot: str | None
    side: str
    shares: int


class TooBigError(ValueError):
    """The perfect total of this level passes the limit, so it can't be in the game."""


def perfect_answers(
    prices: Iterable[PriceRow],
    engine: str,
    known_answers: Iterable[Answer],
    known_orders: Iterable[OrderRow],
) -> tuple[list[Answer], list[OrderRow]]:
    """Known answers are used again only for the same prices, limit and engine.

    `engine` is the fingerprint of the engine's code. Known answers are always played again. If
    their orders don't fit, for example after a stop in the middle of saving, the level is
    calculated again.
    """
    known = {answer.level: answer for answer in known_answers}
    orders_of: dict[int, list[OrderRow]] = defaultdict(list)
    for order in known_orders:
        orders_of[order.level].append(order)

    answers, orders = [], []
    for level, game in game_rounds(prices).items():
        old = known.get(level)
        if old and old == Answer(level, game.round_id, game.limit, engine, old.total):
            rows = _played_again(old, game, orders_of[level])
            if rows:
                answers.append(old)
                orders += rows
                continue
        best = best_play(game)
        if not isinstance(best, BestPlay):
            raise TooBigError(f"the perfect total of level {level} is too big")
        answers.append(Answer(level, game.round_id, game.limit, engine, best.total))
        orders += _order_rows(level, game, best)
    return answers, orders


def _played_again(answer: Answer, game: GameRound, saved: list[OrderRow]) -> list[OrderRow] | None:
    """The saved orders in the right order, or None if they don't give the saved answer."""
    try:
        rows = _order_rows(answer.level, game, _best_from(answer, saved))
    except BadRoundError:
        return None
    return rows if sorted(rows, key=repr) == sorted(saved, key=repr) else None


def game_rounds(prices: Iterable[PriceRow]) -> dict[int, GameRound]:
    """Only the 30 played days. The engine never needs the days before."""
    cents: dict[int, dict[tuple[int, str], int]] = defaultdict(dict)
    for row in prices:
        if row.day < 1:
            continue
        if (row.day, row.slot) in cents[row.level]:
            raise BadRoundError(f"level {row.level} has a price twice")
        cents[row.level][row.day, row.slot] = row.cents
    days = range(1, DAYS_PLAYED + 1)
    expected = {(day, slot) for day in days for slot in SLOTS}
    games = {}
    for level, found in sorted(cents.items()):
        if found.keys() != expected:
            raise BadRoundError(f"level {level} doesn't have exactly 5 stocks and 30 days")
        rows = tuple(tuple(found[day, slot] for slot in SLOTS) for day in days)
        games[level] = GameRound(SLOTS, rows, START_CASH)
    return games


def _order_rows(level: int, game: GameRound, best: BestPlay) -> list[OrderRow]:
    """The engine plays the orders by the normal rules before it returns them."""
    rows = []
    for day, move in enumerate(orders_for(game, best), start=1):
        if not move:
            rows.append(OrderRow(level, day, None, "wait", 0))
        rows += [OrderRow(level, day, order.stock, order.side, order.shares) for order in move]
    return rows


def _best_from(answer: Answer, orders: list[OrderRow]) -> BestPlay:
    """Turn saved orders back into the shares that are held after every day."""
    changes = {
        (order.day, order.slot): order.shares if order.side == "buy" else -order.shares
        for order in orders
        if order.side != "wait"
    }
    held = dict.fromkeys(SLOTS, 0)
    shares = []
    for day in range(1, DAYS_PLAYED):
        held = {slot: count + changes.get((day, slot), 0) for slot, count in held.items()}
        shares.append(tuple(held.values()))
    return BestPlay(answer.round_id, answer.limit, answer.total, tuple(shares))
