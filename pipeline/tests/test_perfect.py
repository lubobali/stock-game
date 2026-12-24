import pytest
from stock_engine.best import best_play
from stock_engine.errors import BadRoundError
from stock_engine.game_round import GameRound

from stock_pipeline import perfect
from stock_pipeline.perfect import Answer, OrderRow, PriceRow, TooBigError, perfect_answers

SLOTS = "ABCDE"


def level(number: int, jump: int = 11_000) -> list[PriceRow]:
    """Stock A goes from $100 to `jump` cents on day 2. The others never move."""
    rows = []
    for slot in SLOTS:
        for day in range(-250, 31):
            cents = jump if slot == "A" and day >= 2 else 10_000
            rows.append(PriceRow(number, slot, day, cents))
    return rows


@pytest.fixture
def solved(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Counts how often the slow engine really runs."""
    rounds: list[str] = []

    def counted(game: GameRound) -> object:
        rounds.append(game.round_id)
        return best_play(game)

    monkeypatch.setattr(perfect, "best_play", counted)
    return rounds


def test_the_answer_and_its_orders() -> None:
    answers, orders = perfect_answers(level(7), "engine-1", [], [])
    # $10,000 buys 100 shares at $100. One day later each one is worth $10 more.
    assert [(a.level, a.total, a.limit, a.engine) for a in answers] == [
        (7, 1_100_000, 10_000_000, "engine-1")
    ]
    assert orders[0] == OrderRow(7, 1, "A", "buy", 100)
    assert orders[1] == OrderRow(7, 2, "A", "sell", 100)
    assert orders[2:] == [OrderRow(7, day, None, "wait", 0) for day in range(3, 30)]


def test_days_before_the_level_change_nothing() -> None:
    other = [row if row.day >= 1 else row._replace(cents=5) for row in level(7)]
    assert perfect_answers(other, "e", [], []) == perfect_answers(level(7), "e", [], [])


def test_a_known_answer_is_used_again(solved: list[str]) -> None:
    prices = level(1) + level(2, 12_000)
    first = perfect_answers(prices, "e", [], [])
    assert len(solved) == 2
    assert perfect_answers(prices, "e", *first) == first
    assert len(solved) == 2


@pytest.mark.parametrize("change", [{"engine": "old"}, {"limit": 20_000_000}, {"round_id": "x"}])
def test_an_answer_for_something_else_is_calculated_again(
    solved: list[str], change: dict[str, str | int]
) -> None:
    answers, orders = perfect_answers(level(1), "e", [], [])
    other = [Answer(**{**answers[0]._asdict(), **change})]
    assert perfect_answers(level(1), "e", other, orders) == (answers, orders)
    assert len(solved) == 2


def test_only_a_level_that_is_damaged_is_calculated_again(solved: list[str]) -> None:
    prices = level(1) + level(2, 12_000)
    right = answers, orders = perfect_answers(prices, "e", [], [])
    damaged = [
        ([answers[0]._replace(total=1_100_001), answers[1]], orders),
        (answers, [row for row in orders if row.level == 2]),  # Stopped between the two tables
        (answers, orders[1:]),
        (answers, [orders[0]._replace(shares=101), *orders[1:]]),
        (answers, [orders[0]._replace(shares=-5), *orders[1:]]),
        (answers, [*orders, orders[0]]),
        (answers, [*orders, orders[2]]),
    ]
    first = solved[0]
    solved.clear()
    for known in damaged:
        assert perfect_answers(prices, "e", *known) == right
    assert solved == [first] * len(damaged)


def test_a_missing_or_double_price_stops() -> None:
    with pytest.raises(BadRoundError):
        perfect_answers(level(1)[:-1], "e", [], [])
    with pytest.raises(BadRoundError):
        perfect_answers(level(1) + level(1)[-1:], "e", [], [])


def test_a_level_that_is_too_big_is_never_published_empty() -> None:
    with pytest.raises(TooBigError, match="level 3"):
        perfect_answers(level(3, 1_000_000), "e", [], [])
