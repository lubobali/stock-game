"""Results are compared exactly and rounded only for display."""

from fractions import Fraction

import pytest

from stock_engine.errors import BadRoundError
from stock_engine.game_round import GameRound
from stock_engine.play import Order, play_round
from stock_engine.results import (
    average_return,
    average_return_per_player,
    held_profit,
    percent_return,
    places,
    show_percent,
)

START = 1_000_000


def test_profit_per_stock_covers_only_shares_still_held() -> None:
    game = GameRound(("A",), ((100,), (101,), (103,), (100,), (100,)), 1_000)
    moves = [[Order("A", side, 1)] for side in ("buy", "buy", "sell", "buy")]
    end = play_round(game, moves)[-1]
    assert held_profit(end.portfolio, {"A": 100}) == {"A": Fraction(-1, 2)}
    assert end.total - game.start_cash == 2


def test_every_held_stock_has_its_own_profit() -> None:
    game = GameRound(("A", "B"), ((1, 1), (2, 3)), 10)
    end = play_round(game, [[Order("A", "buy", 1), Order("B", "buy", 1)]])[-1]
    assert held_profit(end.portfolio, game.prices_on(2)) == {"A": 1, "B": 2}


def test_a_stock_that_is_not_held_has_no_profit() -> None:
    game = GameRound(("A",), ((100,), (300,), (500,)), 1_000)
    end = play_round(game, [[Order("A", "buy", 1)], [Order("A", "sell", 1)]])[-1]
    assert held_profit(end.portfolio, {"A": 500}) == {"A": 0}


@pytest.mark.parametrize(
    ("total", "start", "exact"),
    [
        (1_500_000, START, Fraction(50)),
        (500_000, START, Fraction(-50)),
        (START + 1, START, Fraction(1, 10_000)),
        (0, START, Fraction(-100)),
        (0, 0, None),
    ],
)
def test_percent_return_is_exact(total: int, start: int, exact: Fraction | None) -> None:
    assert percent_return(total, start) == exact


@pytest.mark.parametrize(
    ("exact", "shown"),
    [
        (Fraction(1, 10_000), "0.00%"),
        (Fraction(-1, 10_000), "0.00%"),
        (Fraction(1, 200), "0.01%"),
        (Fraction(-1, 200), "-0.01%"),
        (Fraction(1234567, 1000), "1234.57%"),
        (Fraction(-5, 2), "-2.50%"),
        (None, "N/A"),
    ],
)
def test_percent_is_shown_with_two_decimals(exact: Fraction | None, shown: str) -> None:
    assert show_percent(exact) == shown


def test_rounds_that_start_with_nothing_are_left_out_of_the_average() -> None:
    assert average_return([Fraction(10), None, Fraction(-5)]) == Fraction(5, 2)
    assert average_return([Fraction(1), Fraction(2), Fraction(4), Fraction(9)]) == 4
    assert average_return([None]) is None
    assert average_return([]) is None


def test_tied_players_share_a_place_and_the_next_place_is_skipped() -> None:
    scores = {"You": 300, "ChatGPT": 500, "Claude": 500, "Gemini": 100}
    assert places(scores) == {"ChatGPT": 1, "Claude": 1, "You": 3, "Gemini": 4}
    assert list(places(scores)) == ["ChatGPT", "Claude", "You", "Gemini"], "best first"


def test_one_cent_decides_even_if_both_show_the_same_percent() -> None:
    returns = {"You": percent_return(START + 1, START), "Claude": percent_return(START, START)}
    assert show_percent(returns["You"]) == show_percent(returns["Claude"]) == "0.00%"
    assert places({"You": START + 1, "Claude": START}) == {"You": 1, "Claude": 2}


def test_many_rounds_are_ranked_by_the_exact_average() -> None:
    returns = {
        "You": {"r1": Fraction(1, 10_000), "r2": Fraction(0)},
        "Claude": {"r1": Fraction(0), "r2": Fraction(0)},
    }
    averages = average_return_per_player(returns)
    assert averages == {"You": Fraction(1, 20_000), "Claude": Fraction(0)}
    assert places(averages) == {"You": 1, "Claude": 2}


def test_players_must_have_played_the_same_rounds() -> None:
    with pytest.raises(BadRoundError, match="same rounds"):
        average_return_per_player(
            {"You": {"r1": Fraction(1)}, "Claude": {"r1": Fraction(1), "r2": Fraction(9)}}
        )


def test_a_round_is_na_for_everyone_or_for_no_one() -> None:
    with pytest.raises(BadRoundError, match="N/A"):
        average_return_per_player({"You": {"r1": None}, "Claude": {"r1": Fraction(1)}})


def test_players_cannot_be_ranked_without_a_single_score() -> None:
    with pytest.raises(BadRoundError, match="score"):
        average_return_per_player({"You": {"r1": None}, "Claude": {"r1": None}})


@pytest.mark.parametrize("bad", [float("nan"), 1.5, "5", True, None])
def test_only_exact_scores_can_be_ranked(bad: object) -> None:
    with pytest.raises(BadRoundError, match="exact"):
        places({"You": bad, "Claude": 1})


@pytest.mark.parametrize("bad", [float("nan"), 1.5, "5", True])
def test_only_exact_returns_can_be_averaged(bad: object) -> None:
    with pytest.raises(BadRoundError, match="exact"):
        average_return([Fraction(1), bad])


@pytest.mark.parametrize(("total", "start"), [(1.5, 1), (1, 1.5), (-1, 1), (1, -1), (True, 1)])
def test_a_percent_needs_whole_cents(total: object, start: object) -> None:
    with pytest.raises(BadRoundError, match=r"cash|total"):
        percent_return(total, start)
