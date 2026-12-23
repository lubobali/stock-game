"""Calculate the most money anyone could have made in a real round."""

import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

from stock_engine.best import BestPlay, TooBig, best_play, orders_for
from stock_engine.game_round import GameRound

from stock_prices.clean import Prices
from stock_prices.rounds import DAYS_PLAYED, SLOTS, Pick

START_CASH = 1_000_000


@dataclass(frozen=True)
class Answer:
    round_id: str
    limit: int
    total: int | None
    """None means too big."""
    seconds: float


def to_round(prices: Prices, pick: Pick) -> GameRound:
    end = pick.day_1 + DAYS_PLAYED
    if end > len(prices.days):
        raise ValueError(f"round {pick.number} goes past the last day")
    rows = zip(*(prices.cents[stock][pick.day_1 : end] for stock in pick.stocks), strict=True)
    return GameRound(SLOTS[: len(pick.stocks)], tuple(rows), START_CASH)


def perfect_total(game: GameRound) -> BestPlay | TooBig:
    """The perfect answer. The normal game rules play it once more to check the total."""
    best = best_play(game)
    if isinstance(best, BestPlay):
        orders_for(game, best)
    return best


def all_totals(games: Sequence[GameRound], workers: int) -> list[Answer]:
    """Several rounds at the same time, in the same order as the games."""
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(_timed, games))


def all_answers(games: Sequence[GameRound], workers: int) -> list[BestPlay | TooBig]:
    """The complete answers with their shares, in the same order as the games."""
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(perfect_total, games))


def _timed(game: GameRound) -> Answer:
    start = time.perf_counter()
    best = perfect_total(game)
    total = best.total if isinstance(best, BestPlay) else None
    return Answer(game.round_id, game.limit, total, time.perf_counter() - start)
