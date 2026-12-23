from fractions import Fraction

import pytest

from stock_prices.clues import DAYS_NEEDED, Clues, clues_on, risk_word

FLAT = [10_000] * DAYS_NEEDED
SAME = [100] * DAYS_NEEDED


def test_nothing_happens() -> None:
    assert clues_on(FLAT, SAME) == Clues(0, 10_000, 10_000, 100, 0, "low")


@pytest.mark.parametrize(
    ("before", "now", "trend"),
    [
        (10_000, 10_800, 800),
        (10_000, 9_200, -800),
        (20_000, 19_999, -1),  # -0.005% is shown as -0.01%
        (20_000, 20_001, 1),
        (30_000, 30_001, 0),  # 0.0033%
        (3, 1, -6_667),
    ],
)
def test_trend_compares_with_5_days_ago(before: int, now: int, trend: int) -> None:
    cents = [*FLAT[:-6], before, 1, 2, 3, 4, now]
    assert clues_on(cents, SAME).trend == trend


def test_high_and_low_use_exactly_252_days_with_today() -> None:
    assert DAYS_NEEDED == 252
    cents = [1, *FLAT[2:], 20_000]
    assert (clues_on(cents, SAME).low, clues_on(cents, SAME).high) == (1, 20_000)
    # One day later the oldest price is out.
    later = [*cents, 10_000]
    assert (clues_on(later, [*SAME, 100]).low, clues_on(later, [*SAME, 100]).high) == (
        10_000,
        20_000,
    )


@pytest.mark.parametrize(
    ("today", "activity"), [(200, 200), (0, 0), (1, 1), (100, 100), (333, 333)]
)
def test_activity_compares_with_the_30_days_before(today: int, activity: int) -> None:
    # The volume 31 days ago is huge and must not count.
    volume = [*SAME[:-32], 10**12, *[100] * 30, today]
    volume = [100] * (DAYS_NEEDED - len(volume)) + volume
    assert clues_on(FLAT, volume).activity == activity


def test_activity_is_empty_without_any_volume_before() -> None:
    assert clues_on(FLAT, [*SAME[:-31], *[0] * 30, 5]).activity is None


def test_risk_is_the_average_of_30_changes_without_the_minus_signs() -> None:
    # Up 10%, then down 10%: 20% in two of 30 changes.
    cents = [*FLAT[:-2], 11_000, 9_900]
    clues = clues_on(cents, SAME)
    assert (clues.risk, clues.risk_word) == (67, "low")
    # The change 31 days ago must not count.
    older = [*FLAT[:-31], *[20_000] * 31]
    assert clues_on(older, SAME).risk == 0


def test_risk_shown_as_1_percent_can_still_be_low() -> None:
    # 29 flat days and one rise of 29.99%.
    clues = clues_on([*FLAT[:-1], 12_999], SAME)
    assert (clues.risk, clues.risk_word) == (100, "low")


@pytest.mark.parametrize(
    ("percent", "word"),
    [
        (Fraction(999_999, 1_000_000), "low"),
        (Fraction(1), "medium"),
        (Fraction(5, 2), "medium"),
        (Fraction(2_500_001, 1_000_000), "high"),
    ],
)
def test_the_borders_of_the_risk_words(percent: Fraction, word: str) -> None:
    assert risk_word(percent) == word


def test_too_few_days_are_refused() -> None:
    with pytest.raises(ValueError, match="252"):
        clues_on(FLAT[1:], SAME[1:])
    with pytest.raises(ValueError, match="252"):
        clues_on(FLAT, SAME[1:])
