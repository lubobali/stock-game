"""Measure the time and memory of the perfect answer. All prices are made up.

python tools/measure.py CASE [RUNS]     CASE is normal, slow or largest
"""

import platform
import resource
import sys
import time
from multiprocessing import get_context
from random import Random
from statistics import median

from stock_engine.best import BestPlay, best_play, orders_for
from stock_engine.game_round import GameRound


def normal(run: int) -> GameRound:
    """5 stocks, 30 days, $10,000. Prices from $20 to $600 move about 2% a day."""
    rng = Random(run)
    rows = [[rng.randint(2_000, 60_000) for _ in range(5)]]
    for _ in range(29):
        rows.append([max(1, round(price * (1 + rng.gauss(0, 0.02)))) for price in rows[-1]])
    return GameRound(tuple("ABCDE"), rows, 1_000_000)


def slow(_run: int) -> GameRound:
    """5 stocks and 30 days, but close to the $100,000 limit all the time."""
    return _always_rising(stocks=5, days=30)


def largest(_run: int) -> GameRound:
    """The most stocks and days we allow, close to the limit all the time."""
    return _always_rising(stocks=50, days=250)


def _always_rising(stocks: int, days: int) -> GameRound:
    """Every stock rises 1 cent every day, so no stock and no day can be skipped.

    Prices go from about $1,000 down to $200. The cheapest stock is last, so every stock
    changes most of the table. With equal prices this would be too easy.
    """
    names = tuple(f"S{number}" for number in range(stocks))
    first = [100_000 - 80_000 * number // (stocks - 1) for number in range(stocks)]
    rows = [tuple(price + day for price in first) for day in range(days)]
    return GameRound(names, rows, 9_870_000)


CASES = {"normal": normal, "slow": slow, "largest": largest}


def measure(case: str, run: int) -> tuple[float, float]:
    """Seconds and the highest memory in MB, for one round in a new process."""
    game = CASES[case](run)
    start = time.perf_counter()
    best = best_play(game)
    seconds = time.perf_counter() - start
    if not isinstance(best, BestPlay):
        raise TypeError("this case must have an answer")
    orders_for(game, best)  # stops if the answer doesn't give its own total
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return seconds, peak / (1_000_000 if sys.platform == "darwin" else 1_000)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or sys.argv[1] not in CASES:
        sys.exit(__doc__)
    case, runs = sys.argv[1], int(sys.argv[2]) if len(sys.argv) == 3 else 1
    results = []
    for run in range(1, runs + 1):
        with get_context("spawn").Pool(1) as pool:
            results.append(pool.apply(measure, (case, run)))
    times, peaks = zip(*results, strict=True)
    print(
        f"{case}: {runs} runs, {median(times):.1f} s in the middle "
        f"({min(times):.1f} to {max(times):.1f}), at most {max(peaks):.0f} MB. "
        f"Python {platform.python_version()}, {platform.system()} {platform.machine()}"
    )
