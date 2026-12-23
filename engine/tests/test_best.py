"""The perfect answer: examples worked out by hand, then a comparison with the check program."""

from collections import Counter
from dataclasses import replace
from random import Random

import pytest
from full_search import highest_totals
from strategies import NAMES, random_moves

from stock_engine.best import BestPlay, TooBig, best_day, best_play, orders_for
from stock_engine.errors import BadRoundError
from stock_engine.game_round import GameRound
from stock_engine.limits import DEFAULT_LIMIT, MAX_LIMIT
from stock_engine.play import Order, Status, play_round


def game(*prices: tuple[int, ...], cash: int, limit: int = DEFAULT_LIMIT) -> GameRound:
    return GameRound(tuple("ABCDEF")[: len(prices[0])], prices, cash, limit)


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


def too_big_day(round_: GameRound) -> int:
    answer = best_play(round_)
    assert isinstance(answer, TooBig)
    assert (answer.round_id, answer.limit) == (round_.round_id, round_.limit)
    return answer.day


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
    "fifth of five stocks": (((1,) * 5, (1, 1, 1, 1, 2)), 10, 20),
    "sixth of six stocks": (((1,) * 6, (1, 1, 1, 1, 1, 2)), 10, 20),
    "mixes two of five stocks": (((7, 3, 40, 40, 40), (11, 4, 40, 40, 40)), 10, 15),
    "rises only on day 31": (((1,),) * 30 + ((2,),), 10, 20),
    "third of four stocks": (((1, 1, 1, 1), (1, 1, 2, 1)), 10, 20),
    "fifth of five rising stocks": (
        (*[(10_000,) * 5] * 29, (10_001, 10_001, 10_001, 10_001, 20_000)),
        1_000_000,
        2_000_000,
    ),
    "switches stocks at $100": (
        ((10_000, 10_000), (20_000, 10_000), (20_000, 20_000)),
        1_000_000,
        4_000_000,
    ),
    "switches stocks": (((100, 100), (200, 100), (200, 200)), 1_000_000, 4_000_000),
}


@pytest.mark.parametrize(("prices", "cash", "total"), EXAMPLES.values(), ids=EXAMPLES)
def test_examples_worked_out_by_hand(
    prices: tuple[tuple[int, ...], ...], cash: int, total: int
) -> None:
    assert solved(game(*prices, cash=cash)).total == total
    if cash <= 10:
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
    assert too_big_day(over) == 2


def test_too_big_stays_too_big_after_a_crash() -> None:
    assert too_big_day(game((10,), (21,), (1,), cash=10, limit=20)) == 2
    assert too_big_day(game((10,), (10,), (21,), cash=10, limit=20)) == 3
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
            assert too_big_day(round_) == too_big[0], round_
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
        results = play_round(round_, random_moves(rng, round_, always_legal=True))
        assert all(result.status is not Status.BROKEN for result in results)
        assert max(result.total for result in results) <= best.total


@pytest.mark.tie
def test_the_same_round_always_gives_the_same_shares() -> None:
    # Both stocks are equally good. The first one in the list wins.
    assert best_day(10, (5, 5), (6, 6)) == (2, 0)


def test_a_stock_that_does_not_rise_is_never_bought() -> None:
    assert best_day(10, (1, 7), (1, 11)) == (0, 1)
    assert best_day(10, (1, 7), (0, 11)) == (0, 1)


def test_too_big_on_a_late_day_names_that_day() -> None:
    assert too_big_day(game(*[(1,)] * 30, (2,), cash=1, limit=1)) == 31
    assert too_big_day(game(*[(1,)] * 4, (2,), cash=1, limit=1)) == 5


def test_numbers_that_do_not_fit_in_16_or_32_bits() -> None:
    assert solved(game((1,), (2,), cash=65_536)).total == 131_072
    assert too_big_day(game((1,), (65_537,), cash=65_536)) == 2


def test_an_answer_for_another_round_is_refused() -> None:
    first, other = game((1,), (2,), cash=10), game((5,), (9,), cash=10)
    best = solved(first)
    with pytest.raises(BadRoundError, match="another round"):
        orders_for(other, best)


def test_an_answer_for_another_limit_is_refused() -> None:
    first, other = (game((1,), (2,), cash=10, limit=limit) for limit in (20, 19))
    assert first.round_id == other.round_id
    assert too_big_day(other) == 2
    with pytest.raises(BadRoundError, match="another limit"):
        orders_for(other, solved(first))


def test_a_renamed_stock_makes_it_another_round() -> None:
    first, other = (GameRound((name,), ((1,), (2,)), 10) for name in ("A", "B"))
    with pytest.raises(BadRoundError, match="another round"):
        orders_for(other, solved(first))


@pytest.mark.parametrize(
    "change",
    [
        {"total": 11.0},
        {"total": 21},
        {"shares": ((True,),)},
        {"shares": ((1.0,),)},
        {"shares": ((-1,),)},
        {"shares": ((1, 0),)},
        {"shares": ((),)},
        {"shares": (1,)},
        {"shares": ()},
        {"shares": ((1,), (1,))},
        {"shares": None},
    ],
    ids=str,
)
def test_a_badly_loaded_answer_is_refused(change: dict[str, object]) -> None:
    round_ = game((1,), (2,), cash=1, limit=20)
    with pytest.raises(BadRoundError):
        orders_for(round_, replace(solved(round_), **change))


def test_an_answer_that_was_changed_is_refused() -> None:
    round_ = game((1,), (2,), cash=10)
    best = solved(round_)
    for wrong in (replace(best, total=21), replace(best, shares=((11,),))):
        with pytest.raises(BadRoundError, match="perfect answer"):
            orders_for(round_, wrong)


@pytest.mark.parametrize("seed", range(3))
def test_a_real_size_round_matches_simple_counting(seed: int) -> None:
    """5 stocks, 30 days and $10,000, but only 2 stocks rise each day.

    With 2 stocks we can simply try every number of shares of the first one.
    """
    rng = Random(seed)
    rows = [[rng.randint(2_000, 60_000) for _ in NAMES]]
    money = 1_000_000
    for _ in range(29):
        today = rows[-1]
        first, second = rng.sample(range(5), 2)
        rows.append([max(1, price - rng.randint(0, price // 50)) for price in today])
        rows[-1][first] = today[first] + rng.randint(1, today[first] // 50 + 1)
        rows[-1][second] = today[second] + rng.randint(1, today[second] // 50 + 1)
        gain = [rows[-1][first] - today[first], rows[-1][second] - today[second]]
        money += max(
            count * gain[0] + (money - count * today[first]) // today[second] * gain[1]
            for count in range(money // today[first] + 1)
        )
    assert solved(GameRound(NAMES, rows, 1_000_000)).total == money


def test_an_impossible_order_is_refused_even_if_the_total_is_right() -> None:
    round_ = game((5,), (5,), cash=10)
    wrong = replace(solved(round_), shares=((3,),))
    with pytest.raises(BadRoundError, match="perfect answer"):
        orders_for(round_, wrong)


@pytest.mark.tie
def test_another_equally_good_answer_is_accepted() -> None:
    round_ = game((5, 5), (6, 6), cash=10)
    best = solved(round_)
    assert best.shares == ((2, 0),)
    for shares in ((1, 1), (0, 2)):
        assert orders_for(round_, replace(best, shares=(shares,)))


def test_the_highest_price_and_the_highest_limit() -> None:
    assert solved(game((1,), (1_000_000,), cash=10)).total == 10_000_000
    assert too_big_day(game((1,), (1_000_000,), cash=11)) == 2
    assert solved(game((1_000_000,), (1_000_000,), cash=10_000_000)).total == 10_000_000
    assert too_big_day(game((1_000_000,), (999_999,), (1_000_000,), cash=10_000_000)) == 3


def test_50_stocks_and_250_days() -> None:
    """Every day one stock goes from 50 to 51 cents, and the next day back to 50."""
    rows, money = [(50,) * 50], 100
    for day in range(1, 250):
        rows.append(tuple(51 if stock == day % 50 else 50 for stock in range(50)))
        money += money // 50
    round_ = GameRound(tuple(f"S{stock}" for stock in range(50)), rows, 100)
    assert solved(round_).total == money


def test_exactly_the_highest_limit_has_an_answer_and_one_cent_more_is_too_big() -> None:
    prices = ((950_000,), (1_000_000,))
    assert solved(game(*prices, cash=19_000_000, limit=MAX_LIMIT)).total == MAX_LIMIT == 20_000_000
    assert too_big_day(game(*prices, cash=19_000_001, limit=MAX_LIMIT)) == 2


@pytest.mark.parametrize("cash", [19_000_000, 19_123_457])
def test_close_to_the_highest_limit_two_stocks_match_a_full_count(cash: int) -> None:
    # Try every possible number of A shares, and put the rest in B.
    now, later = (7_919, 6_133), (8_101, 6_277)
    gains = [
        a * (later[0] - now[0]) + (cash - a * now[0]) // now[1] * (later[1] - now[1])
        for a in range(cash // now[0] + 1)
    ]
    assert solved(game(now, later, cash=cash, limit=MAX_LIMIT)).total == cash + max(gains)


def test_a_saved_answer_that_goes_over_the_limit_on_the_way_is_refused() -> None:
    round_ = game((1,), (2,), (1,), cash=10, limit=10)
    assert too_big_day(round_) == 2
    fake = BestPlay(round_.round_id, 10, 10, ((10,), (10,)))
    with pytest.raises(BadRoundError, match="limit"):
        orders_for(round_, fake)


def test_a_saved_answer_that_once_had_more_money_than_at_the_end_is_refused() -> None:
    round_ = game((1,), (2,), (1,), cash=10, limit=100)
    fake = BestPlay(round_.round_id, 100, 10, ((10,), (10,)))
    with pytest.raises(BadRoundError, match="more money"):
        orders_for(round_, fake)


@pytest.mark.parametrize(("limit", "same"), [(20, 20.0), (1, True)])
def test_a_saved_limit_must_be_a_whole_number(limit: int, same: object) -> None:
    round_ = game((1,), (1,), cash=1, limit=limit)
    with pytest.raises(BadRoundError, match="limit"):
        orders_for(round_, replace(solved(round_), limit=same))


def test_above_the_normal_limit_every_day_uses_the_limit_of_the_round() -> None:
    round_ = game((1,), (1,), (1,), cash=10_000_001, limit=MAX_LIMIT)
    assert solved(round_).total == 10_000_001


def test_above_the_normal_limit_every_stock_counts() -> None:
    prices = ((10_000,) * 5, (10_000, 10_000, 10_000, 10_000, 10_001))
    assert solved(game(*prices, cash=10_000_001, limit=MAX_LIMIT)).total == 10_001_001


def test_reaching_the_highest_limit_is_fine_until_a_later_day_goes_over_it() -> None:
    prices = ((950_000,), (1_000_000,), (1_000_000,))
    at_limit = game(*prices, cash=19_000_000, limit=MAX_LIMIT)
    assert solved(at_limit).total == MAX_LIMIT
    over = game((950_000,), (999_999,), (1_000_000,), (1,), cash=19_000_020, limit=MAX_LIMIT)
    # Day 2: 20 shares make 999,980, so the total is exactly the limit. Day 3 adds 20 cents.
    assert too_big_day(over) == 3


def test_the_biggest_possible_jump_is_too_big_at_once() -> None:
    assert too_big_day(game((1,), (1_000_000,), cash=MAX_LIMIT, limit=MAX_LIMIT)) == 2
