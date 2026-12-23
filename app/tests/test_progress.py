import pytest

from stock_app.progress import LAST_DAY, Progress, WrongDay


def test_starts_on_day_1() -> None:
    assert Progress().day == 1


def test_goes_through_all_30_days() -> None:
    progress = Progress()
    seen = [progress.day]
    while progress.day < LAST_DAY:
        seen.append(progress.next_day(progress.day))
    assert seen == list(range(1, 31))


def test_the_same_click_counts_only_once() -> None:
    progress = Progress()
    progress.next_day(1)
    with pytest.raises(WrongDay):
        progress.next_day(1)
    assert progress.day == 2


@pytest.mark.parametrize("day", [0, -1, 2, 30, 31])
def test_no_jumping(day: int) -> None:
    progress = Progress()
    with pytest.raises(WrongDay):
        progress.next_day(day)
    assert progress.day == 1


def test_nothing_after_day_30() -> None:
    progress = Progress()
    for day in range(1, 30):
        progress.next_day(day)
    with pytest.raises(WrongDay):
        progress.next_day(30)
    assert progress.day == 30
