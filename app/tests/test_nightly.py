from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from nightly import copy_progress, night, restart

from stock_app.progress import Progress


class FakeApps:
    """Stands in for Databricks, which we can't call in a test."""

    def __init__(self, compute: str = "ACTIVE", after_start: str = "RUNNING") -> None:
        self.compute = compute
        self.after_start = after_start
        self.calls: list[str] = []

    def get(self, name: str) -> SimpleNamespace:
        app_state = self.after_start if self.compute == "ACTIVE" else "UNAVAILABLE"
        return SimpleNamespace(
            compute_status=SimpleNamespace(state=SimpleNamespace(value=self.compute)),
            app_status=SimpleNamespace(state=SimpleNamespace(value=app_state)),
        )

    def stop_and_wait(self, name: str) -> None:
        assert self.compute == "ACTIVE"
        self.compute = "STOPPED"
        self.calls.append(f"stop {name}")

    def start_and_wait(self, name: str) -> None:
        assert self.compute == "STOPPED"
        self.compute = "ACTIVE"
        self.calls.append(f"start {name}")


def connect(settings: dict[str, str]) -> psycopg.Connection:
    return psycopg.connect(host=settings["PGHOST"], user="game", dbname="postgres")


def test_a_copy_brings_everything_back(
    progress: Progress, settings: dict[str, str], tmp_path: Path
) -> None:
    for day in (1, 2, 3):
        progress.finish_day("ana", day)
    progress.finish_day('strange "name", with\nnew line', 1)
    with connect(settings) as connection:
        before = connection.execute("SELECT * FROM game.finished_days ORDER BY 1, 4").fetchall()
        copy = copy_progress(connection, tmp_path)
        connection.execute("DELETE FROM game.finished_days")
        with connection.cursor().copy(
            "COPY game.finished_days FROM STDIN (FORMAT csv, HEADER)"
        ) as back:
            back.write(copy.read_bytes())
        after = connection.execute("SELECT * FROM game.finished_days ORDER BY 1, 4").fetchall()
    assert len(before) == 4
    assert after == before


def test_a_second_copy_keeps_the_first(
    progress: Progress, settings: dict[str, str], tmp_path: Path
) -> None:
    with connect(settings) as connection:
        copy_progress(connection, tmp_path)
        copy_progress(connection, tmp_path)
    assert len(list(tmp_path.iterdir())) == 2


def test_restart_turns_the_app_off_and_on() -> None:
    apps = FakeApps()
    restart(apps, "stock-game")
    assert apps.calls == ["stop stock-game", "start stock-game"]


def test_an_app_that_is_already_off_is_only_turned_on() -> None:
    apps = FakeApps(compute="STOPPED")
    restart(apps, "stock-game")
    assert apps.calls == ["start stock-game"]


def test_it_says_when_the_app_does_not_come_back() -> None:
    with pytest.raises(RuntimeError, match="CRASHED"):
        restart(FakeApps(after_start="CRASHED"), "stock-game", tries=2, pause=0)


def test_the_app_restarts_even_if_the_copy_fails() -> None:
    apps = FakeApps()

    def broken_copy() -> None:
        raise OSError("disk full")

    with pytest.raises(OSError, match="disk full"):
        night(broken_copy, apps, "stock-game")
    assert apps.calls == ["stop stock-game", "start stock-game"]
