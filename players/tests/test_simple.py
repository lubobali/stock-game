import pytest
from made_up import made_up_level
from stock_engine.play import Order, Status

from stock_players.simple import nothing, play_simple, random_moves


def test_nothing_always_ends_with_the_starting_money() -> None:
    results = play_simple(made_up_level(), nothing)
    assert len(results) == 30
    assert results[-1].total == 1_000_000


@pytest.mark.parametrize("number", range(1, 21))
def test_random_makes_only_legal_moves(number: int) -> None:
    results = play_simple(made_up_level(number), random_moves)
    assert all(day.status is not Status.BROKEN for day in results)
    assert sum(day.status is Status.PLAYED for day in results) > 15


def test_random_is_the_same_on_every_computer_and_other_on_every_level() -> None:
    one, two = made_up_level(1), made_up_level(2)
    assert play_simple(one, random_moves) == play_simple(one, random_moves)
    portfolio = play_simple(one, nothing)[0].portfolio
    first = random_moves(one, 2, portfolio)
    assert first == FIXED
    assert first != random_moves(two, 2, portfolio)


FIXED = [Order("A", "buy", 141), Order("C", "buy", 5)]
