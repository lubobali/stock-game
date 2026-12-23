from datetime import date, timedelta

import pytest
from stock_engine.best import BestPlay, TooBig

from stock_prices.clean import Prices
from stock_prices.rounds import Pick
from stock_prices.totals import all_totals, perfect_total, to_round

START = date(2017, 1, 2)


def prices(first: list[int], second: list[int]) -> Prices:
    """Six stocks. The last four never move."""
    size = len(first)
    cents = {"AAA": tuple(first), "BBB": tuple(second)}
    cents |= dict.fromkeys(("CCC", "DDD", "EEE", "FFF"), (1000,) * size)
    days = tuple(START + timedelta(days=n) for n in range(size))
    return Prices(days, cents, dict.fromkeys(cents, (1,) * size))


PICK = Pick(1, ("BBB", "CCC", "AAA", "DDD", "EEE"), 251)


def test_a_round_has_exactly_the_30_days_from_day_1_in_the_picked_order() -> None:
    game = to_round(prices(list(range(1, 301)), list(range(1_001, 1_301))), PICK)
    assert game.stocks == ("BBB", "CCC", "AAA", "DDD", "EEE")
    assert game.start_cash == 1_000_000
    assert len(game.prices) == 30
    assert game.prices[0] == (1_252, 1_000, 252, 1_000, 1_000)
    assert game.prices[-1] == (1_281, 1_000, 281, 1_000, 1_000)


def test_the_perfect_total_of_a_round_worked_out_by_hand() -> None:
    # AAA goes from $100 to $110 once, on game day 2: 100 shares make $1,000.
    first = [10_000] * 252 + [11_000] * 48
    best = perfect_total(to_round(prices(first, [5_000] * 300), PICK))
    assert isinstance(best, BestPlay)
    assert best.total == 1_100_000


def test_prices_before_and_after_the_round_change_nothing() -> None:
    first = [10_000] * 252 + [11_000] * 48
    other = [1] * 251 + first[251:281] + [999_999] * 19
    flat = [5_000] * 300
    assert to_round(prices(first, flat), PICK) == to_round(prices(other, flat), PICK)


def test_a_round_that_is_too_big_says_so() -> None:
    first = [100] * 252 + [2_000] * 48
    assert isinstance(perfect_total(to_round(prices(first, [5_000] * 300), PICK)), TooBig)


def test_a_round_that_goes_past_the_last_day_is_refused() -> None:
    with pytest.raises(ValueError, match="day"):
        to_round(prices([100] * 280, [100] * 280), PICK)


def test_many_rounds_run_in_other_processes_and_keep_their_order() -> None:
    first = [10_000] * 252 + [11_000] * 48
    jump = [100] * 252 + [2_000] * 48
    games = [to_round(prices(rows, [5_000] * 300), PICK) for rows in (first, jump, first)]
    answers = all_totals(games, workers=2)
    assert [answer.total for answer in answers] == [1_100_000, None, 1_100_000]
    assert [answer.round_id for answer in answers] == [game.round_id for game in games]
    assert all(answer.limit == games[0].limit and answer.seconds > 0 for answer in answers)
