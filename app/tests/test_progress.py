from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from stock_app.database import open_pool
from stock_app.progress import Progress


def test_a_new_player_starts_on_day_1(progress: Progress) -> None:
    assert progress.day("ana") == 1


def test_goes_through_all_30_days(progress: Progress) -> None:
    for day in range(1, 30):
        assert progress.finish_day("ana", day)
        assert progress.day("ana") == day + 1
    assert progress.day("ana") == 30


def test_the_same_day_counts_only_once(progress: Progress) -> None:
    assert progress.finish_day("ana", 1)
    assert not progress.finish_day("ana", 1)
    assert progress.day("ana") == 2


@pytest.mark.parametrize("day", [-1, 0, 2, 29, 30, 31, 10**12])
def test_no_jumping(progress: Progress, day: int) -> None:
    assert not progress.finish_day("ana", day)
    assert progress.day("ana") == 1


def test_nothing_after_day_30(progress: Progress) -> None:
    for day in range(1, 30):
        progress.finish_day("ana", day)
    assert not progress.finish_day("ana", 30)
    assert progress.day("ana") == 30


def test_every_player_has_an_own_day(progress: Progress) -> None:
    progress.finish_day("ana", 1)
    progress.finish_day("ana", 2)
    progress.finish_day("ben", 1)
    assert (progress.day("ana"), progress.day("ben"), progress.day("eva")) == (3, 2, 1)


def test_many_clicks_at_once_count_once(progress: Progress) -> None:
    with ThreadPoolExecutor(8) as pool:
        for day in range(1, 11):
            clicks = list(pool.map(lambda _, d=day: progress.finish_day("ana", d), range(8)))
            assert clicks.count(True) == 1
    assert progress.day("ana") == 11


def test_a_restart_loses_nothing(progress: Progress, settings: dict[str, str]) -> None:
    progress.finish_day("ana", 1)
    with open_pool(settings) as pool:
        after_restart = Progress(pool)
        after_restart.create_table()
        assert after_restart.day("ana") == 2


def test_the_database_itself_refuses_a_day_twice(
    progress: Progress, settings: dict[str, str]
) -> None:
    progress.finish_day("ana", 1)
    with (
        open_pool(settings) as pool,
        pool.connection() as connection,
        pytest.raises(psycopg.errors.UniqueViolation),
    ):
        connection.execute("INSERT INTO game.finished_days SELECT * FROM game.finished_days")


def test_a_strange_name_is_only_a_name(progress: Progress) -> None:
    name = "x'); DROP TABLE game.finished_days; --"
    assert progress.finish_day(name, 1)
    assert progress.day(name) == 2
