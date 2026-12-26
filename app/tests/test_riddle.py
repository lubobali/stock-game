"""One part of a level: the best stock, the goal and the hints. Every number is counted by hand."""

import random

import pytest
from stock_engine.game_round import GameRound

from stock_app.hints import Shown, matches
from stock_app.riddle import NoRiddleError, Riddle, make_riddle

SHOWN = {
    "A": Shown(9, -210, 30, 100, 50, 10),
    "B": Shown(8, 140, 40, 200, 60, 11),
    "C": Shown(19, -320, -50, 300, 70, 12),
    "D": Shown(16, -80, 60, 400, 80, 13),
    "E": Shown(7, 60, -10, 500, 90, 14),
}


def a_round(start: int = 1, **moves: list[float]) -> GameRound:
    """Every stock costs $100, so $10,000 buys 100 shares and $1 more is $100 profit.

    `moves` are the prices in dollars on the 9 days after the start.
    """
    days = [[10_000] * 5 for _ in range(30)]
    for slot, prices in moves.items():
        assert len(prices) == 9
        for number, price in enumerate(prices):
            days[start + number]["ABCDE".index(slot)] = round(price * 100)
    return GameRound(tuple("ABCDE"), tuple(map(tuple, days)), 1_000_000)


UP = [101, 102, 103, 104, 105, 104, 103, 102, 101]  # The best is +$500, on the 6th day.
SMALL = [100, 101, 102, 101, 100, 100, 100, 100, 100]  # +$200


def make(game: GameRound, start: int = 1, share: int = 0, level: int = 1) -> Riddle:
    return make_riddle(game, start, SHOWN, share=share, level=level)


@pytest.mark.parametrize("start", [1, 11, 21])
def test_the_best_stock_and_its_day(start: int) -> None:
    riddle = make(a_round(start, A=UP, B=SMALL), start)
    assert (riddle.start, riddle.winner, riddle.best, riddle.best_day) == (
        *(start, "A", 50_000),
        start + 5,
    )


def test_the_hints_name_the_best_stock() -> None:
    riddle = make(a_round(A=UP))
    found = [matches(hint, SHOWN) for hint in riddle.hints]
    assert frozenset.intersection(*found) == {"A"}


@pytest.mark.parametrize(("share", "goal"), [(0, 35_000), (500, 42_500), (1_000, 50_000)])
def test_the_goal_is_a_hidden_share_of_the_best(share: int, goal: int) -> None:
    """70% of $500 is $350. The rest of the way up to $500 is the secret."""
    assert make(a_round(A=UP), share=share).goal == goal


def test_no_other_stock_can_reach_the_goal() -> None:
    second = [100, 100, 100, 104, 100, 100, 100, 100, 100]  # +$400, more than 70% of $500
    assert make(a_round(A=UP, B=second), share=0).goal == 40_100


def test_a_second_stock_that_is_too_close_makes_no_riddle() -> None:
    game = a_round(A=UP, B=UP)
    with pytest.raises(NoRiddleError, match="too close"):
        make(game)


def test_a_second_stock_that_fell_deep_first_still_counts() -> None:
    """With the profit of earlier parts a player can live through its fall."""
    deep = [90, 100, 106, 100, 100, 100, 100, 100, 100]  # First $1,000 down, then $600 up
    with pytest.raises(NoRiddleError, match="falls too low"):
        make(a_round(A=UP, B=deep))


@pytest.mark.parametrize(("low", "fine"), [(95, True), (94, False)])
def test_the_best_stock_is_safe_until_its_best_day(low: int, fine: bool) -> None:
    """Exactly $9,500 is not below the danger line."""
    game = a_round(A=[low, 100, 105, 100, 100, 100, 100, 100, 100])
    if fine:
        assert make(game).winner == "A"
    else:
        with pytest.raises(NoRiddleError, match="falls too low"):
            make(game)


def test_a_fall_after_the_best_day_is_the_risk_of_waiting() -> None:
    assert make(a_round(A=[100, 105, 80, 80, 80, 80, 80, 80, 80])).best_day == 3


@pytest.mark.parametrize(("dollars", "fine"), [(101.5, True), (101.49, False)])
def test_a_flat_part_makes_no_riddle(dollars: float, fine: bool) -> None:
    game = a_round(A=[dollars] * 9)
    if fine:
        assert make(game).best == 15_000
    else:
        with pytest.raises(NoRiddleError, match="flat"):
            make(game)


def test_stocks_that_look_the_same_make_no_riddle() -> None:
    same = dict.fromkeys("ABCDE", SHOWN["A"])
    with pytest.raises(NoRiddleError, match="no clear hints"):
        make_riddle(a_round(A=UP), 1, same, share=0, level=1)


def test_prices_outside_of_the_part_change_nothing() -> None:
    game = a_round(11, A=UP)
    days = [list(row) for row in game.prices]
    for day in (*range(1, 11), *range(21, 31)):
        days[day - 1] = [7_000 + day * n for n in range(1, 6)]
    other = GameRound(tuple("ABCDE"), tuple(map(tuple, days)), 1_000_000)
    assert make(other, 11) == make(game, 11)


def test_a_later_level_has_harder_hints() -> None:
    first, last = (make(a_round(A=UP), level=level).hints for level in (1, 8))
    assert [hint.kind for hint in first] == ["week", "calm"]
    assert first != last
    assert make(a_round(A=UP), level=30).hints == last


@pytest.mark.parametrize(("start", "share"), [(2, 0), (30, 0), (1, -1), (1, 1_001)])
def test_wrong_questions_are_refused(start: int, share: int) -> None:
    with pytest.raises(ValueError, match="there is no"):
        make(a_round(A=UP), start, share)


def test_many_rounds_against_a_second_program() -> None:
    """Simple loops over every stock and day, with whole shares and odd prices."""
    dice = random.Random(11)
    made = 0
    for _ in range(400):
        rows = [[dice.randrange(900, 90_000) for _ in range(5)]]
        for _ in range(29):
            rows.append([max(1, price * dice.randrange(970, 1_032) // 1_000) for price in rows[-1]])
        game = GameRound(tuple("ABCDE"), tuple(map(tuple, rows)), 1_000_000)
        start, share = dice.choice([1, 11, 21]), dice.randrange(1_001)
        try:
            riddle = make(game, start, share)
        except NoRiddleError:
            continue
        made += 1
        most = {}
        for number, slot in enumerate("ABCDE"):
            shares = 1_000_000 // rows[start - 1][number]
            total = [
                1_000_000 + shares * (rows[day - 1][number] - rows[start - 1][number])
                for day in range(start, start + 10)
            ]
            most[slot] = max(total) - 1_000_000
            if slot == riddle.winner:
                assert min(total[: riddle.best_day - start + 1]) >= 950_000
        assert riddle.best == most.pop(riddle.winner)
        assert max(most.values()) < riddle.goal <= riddle.best
        assert riddle.goal * 10 >= riddle.best * 7
        assert riddle.goal % 100 == 0
    assert made > 100
