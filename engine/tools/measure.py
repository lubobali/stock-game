"""Measure the time and memory of the perfect answer. All prices are made up.

python tools/measure.py CASE [RUNS]     CASE is normal, slow, highest or largest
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
from stock_engine.limits import MAX_LIMIT


def normal(run: int) -> GameRound:
    """5 stocks, 30 days, $10,000. First prices are $20 to $600, and they move up to 3% a day."""
    rng = Random(run)
    rows = [[rng.randint(2_000, 60_000) for _ in range(5)]]
    for _ in range(29):
        rows.append([max(1, price * rng.randint(9_700, 10_300) // 10_000) for price in rows[-1]])
    return GameRound(tuple("ABCDE"), rows, 1_000_000)


def slow(_run: int) -> GameRound:
    """5 stocks, 30 days, $10,000. A jump on day 2, then close to the $100,000 limit."""
    rows = [(400,) * 5]
    rows += [tuple(p + day for p in (3_900, 2_950, 2_230, 1_650, 1_200)) for day in range(29)]
    return GameRound(tuple("ABCDE"), rows, 1_000_000)


def highest(_run: int) -> GameRound:
    """Like the slow round, but close to the highest limit, $200,000."""
    rows = [(205,) * 5, *slow(1).prices[1:]]
    return GameRound(tuple("ABCDE"), rows, 1_000_000, MAX_LIMIT)


def largest(_run: int) -> GameRound:
    """The most stocks and days we allow, close to the $100,000 limit all the time.

    Every stock rises 1 cent every day, so no stock and no day can be skipped.

    Prices go from about $1,000 down to $200. The cheapest stock is last, so every stock
    changes most of the table. With equal prices this would be too easy.
    """
    names = tuple(f"S{number}" for number in range(50))
    first = [100_000 - 80_000 * number // 49 for number in range(50)]
    rows = [tuple(price + day for price in first) for day in range(250)]
    return GameRound(names, rows, 9_870_000)


CASES = {"normal": normal, "slow": slow, "highest": highest, "largest": largest}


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
    # The Mac counts bytes, and Linux counts blocks of 1,024 bytes.
    return seconds, peak * (1 if sys.platform == "darwin" else 1_024) / 1_000_000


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
