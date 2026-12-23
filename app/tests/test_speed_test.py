import pytest
from speed_test import PLAYERS, problems

GOOD = [(200, 0.2)] * 290
ROWS = [(player, 29, 29) for player in PLAYERS]


def test_a_good_run_has_no_problems() -> None:
    assert problems(GOOD, ROWS) == []


def test_14_slow_saves_are_allowed_and_15_are_not() -> None:
    assert problems([(200, 1.5)] * 14 + GOOD[14:], ROWS) == []
    assert problems([(200, 1.5)] * 15 + GOOD[15:], ROWS) == ["only 275 of 290 saves under 1 second"]


@pytest.mark.parametrize("status", [0, 409, 500])
def test_every_click_must_be_saved(status: int) -> None:
    assert problems([(status, 0.1), *GOOD[1:]], ROWS) == ["only 289 of 290 clicks saved"]


@pytest.mark.parametrize(
    "rows",
    [ROWS[1:], [*ROWS, ("other", 29, 29)], [*ROWS[1:], (PLAYERS[0], 28, 29)]],
)
def test_exactly_our_players_have_all_days(rows: list[tuple[str, int, int]]) -> None:
    assert problems(GOOD, rows) == ["the saved days are not right"]
