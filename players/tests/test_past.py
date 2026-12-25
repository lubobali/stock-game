from datetime import date, timedelta

import pytest

from stock_players.past import CHANGES, back, past_on

WEEKDAYS = [
    day
    for day in (date(2017, 1, 2) + timedelta(n) for n in range(365 * 8))
    if day.weekday() < 5 and (day.month, day.day) not in ((1, 1), (7, 4), (12, 25))
]


def prices(count: int) -> list[tuple[int, ...]]:
    return [(1_000 + n, 2_000 + 2 * n) for n in range(count)]


def test_every_day_is_in_one_section_and_only_the_last_close_of_it_is_shown() -> None:
    """Counted by hand: 40 days, the last 10 daily, 20 weekly, the first 10 monthly."""
    days = WEEKDAYS[:40]  # Monday January 2 to Friday February 24, 2017
    past = past_on(days, prices(40), daily=10, year=30)
    # The first 10 days are January 2 to 13, so the only month ends on January 13.
    assert past.monthly == ((1_009, 2_018),)
    # January 16 to February 10: four complete weeks.
    assert past.weekly == tuple((1_000 + n, 2_000 + 2 * n) for n in (14, 19, 24, 29))


@pytest.mark.parametrize(
    ("today", "months", "expected"),
    [
        (date(2026, 3, 31), 1, date(2026, 2, 28)),
        (date(2024, 3, 31), 1, date(2024, 2, 29)),
        (date(2024, 2, 29), 12, date(2023, 2, 28)),
        (date(2026, 1, 15), 3, date(2025, 10, 15)),
        (date(2026, 12, 25), 60, date(2021, 12, 25)),
    ],
)
def test_going_back_ends_on_a_real_day(today: date, months: int, expected: date) -> None:
    assert back(today, months) == expected


def test_a_change_starts_at_the_last_close_on_or_before_that_day() -> None:
    days = [d for d in WEEKDAYS if d <= date(2019, 6, 24)]  # June 24, 2018 was a Sunday
    cents = [(100,) if d <= date(2018, 6, 22) else (110,) for d in days]
    changes = past_on(days, cents).changes[0]
    assert dict(zip(CHANGES, changes, strict=True)) == {
        "1W": 0,
        "1M": 0,
        "3M": 0,
        "1Y": 1_000,
        "5Y": None,
        "MAX": 1_000,
    }


def test_a_change_is_rounded_away_from_zero() -> None:
    days = WEEKDAYS[:300]
    cents = [(80_000,)] * 299 + [(79_996,)]  # -0.005 %
    assert past_on(days, cents).changes[0][0] == -1


def test_five_years_count_from_the_exact_day() -> None:
    first = WEEKDAYS[0]  # January 2, 2017
    days = [d for d in WEEKDAYS if d <= date(2022, 1, 3)]
    five = CHANGES.index("5Y")
    assert days[0] == first
    assert past_on([*days[:-1], date(2022, 1, 2)], prices(len(days))).changes[0][five] is not None
    assert past_on([*days[:-1], date(2022, 1, 1)], prices(len(days))).changes[0][five] is None


def test_too_little_history_is_refused() -> None:
    with pytest.raises(ValueError, match="252"):
        past_on(WEEKDAYS[:251], prices(251))
