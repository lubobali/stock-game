"""The perfect answer: examples worked out by hand, then a comparison with the check program."""

from collections import Counter
from random import Random

import pytest
from full_search import highest_totals
from strategies import NAMES, random_moves

from stock_engine.best import BestPlay, TooBig, best_day, best_play, orders_for
from stock_engine.game_round import GameRound
from stock_engine.limits import DEFAULT_LIMIT
from stock_engine.play import Order, Status, play_round


def game(*prices: tuple[int, ...], cash: int, limit: int = DEFAULT_LIMIT) -> GameRound:
    return GameRound(tuple("ABCDE")[: len(prices[0])], prices, cash, limit)


def solved(round_: GameRound) -> BestPlay:
    """The answer, after playing its orders by the normal rules."""
    best = best_play(round_)
    assert isinstance(best, BestPlay)
    results = play_round(round_, orders_for(round_, best))
    assert all(result.status is not Status.BROKEN for result in results)
    assert results[-1].total == best.total
    held = [tuple(r.portfolio.shares(name) for name in round_.stocks) for r in results[:-1]]
    assert held == list(best.shares)
    return best


# Prices, starting cash, and the highest total. All worked out by hand.
EXAMPLES = {
    "no money": (((1,), (9,)), 0, 0),
    "all prices fall": (((5, 9), (4, 8), (3, 1)), 100, 100),
    "prices stay the same": (((5,), (5,)), 100, 100),
    "too expensive by 1 cent": (((101,), (900,)), 100, 100),
    "spends every cent": (((50,), (75,)), 100, 150),
    "keeps the change": (((30,), (40,)), 100, 130),
    # A gains 50% but fits once: 13. B gains 40% and fits twice: 14.
    "biggest percent is not the best": (((6, 5), (9, 7)), 10, 14),
    # 7 + 3 cents: one A (+4) and one B (+1) beat one A (+4) or three B (+3).
    "mixes two stocks": (((7, 3), (11, 4)), 10, 15),
    "buys on the day before the last": (((9,), (5,), (10,)), 10, 20),
    # 10 becomes 20, and all 20 is used again: 40.
    "uses the new money": (((10,), (20,), (40,)), 10, 40),
    "sells before a crash": (((10,), (20,), (1,)), 10, 20),
    "switches stocks": (((100, 100), (200, 100), (200, 200)), 1_000_000, 4_000_000),
}


@pytest.mark.parametrize(("prices", "cash", "total"), EXAMPLES.values(), ids=EXAMPLES)
def test_examples_worked_out_by_hand(
    prices: tuple[tuple[int, ...], ...], cash: int, total: int
) -> None:
    assert solved(game(*prices, cash=cash)).total == total
    if cash <= 100:
        assert highest_totals(prices, cash)[-1] == total


def test_the_best_shares_for_one_day() -> None:
    assert best_day(10, (7, 3), (11, 4)) == (1, 1)
    assert best_day(10, (6, 5), (9, 7)) == (0, 2)
    assert best_day(10, (6, 5), (6, 4)) == (0, 0)


def test_the_orders_trade_only_the_difference() -> None:
    round_ = game((10, 50), (20, 50), (30, 50), (30, 90), cash=20)
    best = solved(round_)
    assert best.shares == ((2, 0), (2, 0), (0, 1))
    assert orders_for(round_, best) == [
        [Order("A", "buy", 2)],
        [],
        [Order("A", "sell", 2), Order("B", "buy", 1)],
    ]


def test_exactly_the_limit_is_an_answer_and_one_cent_more_is_too_big() -> None:
    at_limit = game((99_999, 10), (999_999, 10), cash=1_000_000)
    assert solved(at_limit).total == DEFAULT_LIMIT == 10_000_000
    over = game((99_999, 10), (999_999, 11), cash=1_000_000)
    assert best_play(over) == TooBig(day=2)


def test_too_big_stays_too_big_after_a_crash() -> None:
    assert best_play(game((10,), (21,), (1,), cash=10, limit=20)) == TooBig(day=2)
    assert best_play(game((10,), (10,), (21,), cash=10, limit=20)) == TooBig(day=3)
    assert solved(game((10,), (20,), (1,), cash=10, limit=20)).total == 20


def tiny_round(rng: Random) -> tuple[GameRound, list[int]]:
    """A round for the check program, with its answer. The limit is close to the highest total."""
    # Stocks, days, most cash and lowest price. Mixing stocks needs money and prices above 1.
    sizes = [(1, 4, 12, 1), (2, 2, 40, 3), (2, 3, 16, 3), (2, 4, 6, 1), (3, 2, 24, 3), (3, 3, 6, 1)]
    stocks, days, most_cash, lowest = rng.choice(sizes)
    cash = rng.randint(0, most_cash)
    prices = [tuple(rng.randint(lowest, 9) for _ in range(stocks)) for _ in range(days)]
    if rng.random() < 0.5:  # every stock rises on the last day, so mixing often pays
        prices[-1] = tuple(price + rng.randint(1, 1 + price // 2) for price in prices[-2])
    highest = highest_totals(tuple(prices), cash)
    limit = max(cash, 1, highest[-1] + rng.choice([-3, -1, 0, 1, 50]))
    return game(*prices, cash=cash, limit=limit), highest


@pytest.mark.parametrize("seed", range(8))
def test_the_check_program_agrees_on_every_tiny_round(seed: int) -> None:
    rng, seen = Random(seed), Counter[str]()
    for _ in range(1_250):
        round_, highest = tiny_round(rng)
        too_big = [day for day, total in enumerate(highest, start=1) if total > round_.limit]
        if too_big:
            assert best_play(round_) == TooBig(too_big[0]), round_
            seen["too big"] += 1
            continue
        best = solved(round_)
        assert best.total == highest[-1], round_
        seen["exactly the limit"] += best.total == round_.limit
        seen["mixed stocks"] += any(sum(map(bool, row)) > 1 for row in best.shares)
        seen["made money"] += best.total > round_.start_cash
    # The comparison is only worth something if the hard cases really happen.
    assert min(seen["too big"], seen["exactly the limit"], seen["made money"]) >= 50, seen
    assert seen["mixed stocks"] >= 10, seen


@pytest.mark.parametrize("seed", range(6))
def test_no_random_player_beats_the_perfect_answer_on_a_30_day_round(seed: int) -> None:
    rng = Random(seed)
    rows = [[rng.randint(200, 900) for _ in NAMES]]
    for _ in range(29):
        rows.append([max(1, price * rng.randint(96, 104) // 100) for price in rows[-1]])
    round_ = GameRound(NAMES, rows, 5_000)  # little money keeps this fast
    best = solved(round_)
    assert best.total >= round_.start_cash
    for _ in range(50):
        results = play_round(round_, random_moves(rng, round_))
        assert max(result.total for result in results) <= best.total


def test_the_same_round_always_gives_the_same_shares() -> None:
    # Both stocks are equally good. The first one in the list wins.
    assert best_day(10, (5, 5), (6, 6)) == (2, 0)


def test_a_stock_that_does_not_rise_is_never_bought() -> None:
    assert best_day(10, (1, 7), (1, 11)) == (0, 1)
    assert best_day(10, (1, 7), (0, 11)) == (0, 1)
