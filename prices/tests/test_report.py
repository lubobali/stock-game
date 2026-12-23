import csv
from datetime import date, timedelta
from pathlib import Path

import pytest

from stock_prices.report import middle, save, summary
from stock_prices.rounds import Pick
from stock_prices.totals import Answer

DAYS = tuple(date(2020, 1, 1) + timedelta(days=n) for n in range(5))
PICKS = [Pick(1, ("AAA", "BBB"), 3), Pick(2, ("CCC", "AAA"), 1)]


def answers(*totals: int | None) -> list[Answer]:
    return [Answer(f"id{n}", 500 + n, total, 1.25) for n, total in enumerate(totals, start=1)]


def test_every_row_has_its_own_level(tmp_path: Path) -> None:
    save(tmp_path / "totals.csv", PICKS, answers(111, None), DAYS)
    with (tmp_path / "totals.csv").open(newline="") as file:
        rows = [list(row.values()) for row in csv.DictReader(file)]
    assert rows == [
        ["1", "AAA BBB", "2020-01-04", "id1", "501", "111", "1.2"],
        ["2", "CCC AAA", "2020-01-02", "id2", "502", "", "1.2"],
    ]


@pytest.mark.parametrize(
    ("totals", "expected"), [([5], 5), ([1, 9, 2], 2), ([1, 2, 4, 9], 3), ([1, 2, 3, 9], 3)]
)
def test_the_middle_is_between_the_two_middle_ones(totals: list[int], expected: int) -> None:
    assert middle(totals) == expected


def test_the_summary_shows_dollars() -> None:
    text = summary(answers(1_300_050, 2_000_000, 1_400_000))
    assert text == "3 rounds. Lowest $13,000.50, middle $14,000.00, highest $20,000.00"


def test_a_round_that_is_too_big_is_never_a_success() -> None:
    with pytest.raises(ValueError, match="1 of 2 rounds are too big"):
        summary(answers(1, None))
