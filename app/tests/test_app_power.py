from types import SimpleNamespace

import pytest
from app_power import keep_on, restart


class FakeApps:
    """Stands in for Databricks, which we can't call in a test."""

    def __init__(
        self, compute: str = "ACTIVE", app: str = "RUNNING", broken_starts: int = 0
    ) -> None:
        self.compute = compute
        self.app = app
        self.broken_starts = broken_starts
        self.after_start = "RUNNING"
        self.calls: list[str] = []

    def get(self, name: str) -> SimpleNamespace:
        return SimpleNamespace(
            compute_status=SimpleNamespace(state=SimpleNamespace(value=self.compute), message=""),
            app_status=SimpleNamespace(state=SimpleNamespace(value=self.app)),
        )

    def stop_and_wait(self, name: str) -> None:
        self.calls.append(f"stop {name}")
        self.compute, self.app = "STOPPED", "UNAVAILABLE"

    def start_and_wait(self, name: str) -> None:
        assert self.compute in ("STOPPED", "ERROR")
        self.calls.append(f"start {name}")
        if self.broken_starts:
            self.broken_starts -= 1
            raise OSError("no machine free")
        self.compute, self.app = "ACTIVE", self.after_start


def test_restart_turns_the_app_off_and_on() -> None:
    apps = FakeApps()
    restart(apps, "game")
    assert apps.calls == ["stop game", "start game"]


@pytest.mark.parametrize("compute", ["STOPPED", "ERROR"])
def test_restart_of_an_app_that_is_off_only_turns_it_on(compute: str) -> None:
    apps = FakeApps(compute, "UNAVAILABLE")
    restart(apps, "game")
    assert apps.calls == ["start game"]


def test_a_second_try_after_a_failed_start_brings_the_app_back() -> None:
    apps = FakeApps(broken_starts=1)
    with pytest.raises(OSError, match="no machine free"):
        restart(apps, "game")
    restart(apps, "game")
    assert apps.app == "RUNNING"
    assert apps.calls == ["stop game", "start game", "start game"]


def test_restart_says_when_the_app_does_not_come_back() -> None:
    apps = FakeApps()
    apps.after_start = "CRASHED"
    with pytest.raises(RuntimeError, match="CRASHED"):
        restart(apps, "game", tries=2, pause=0)


@pytest.mark.parametrize("compute", ["STOPPED", "ERROR"])
def test_an_app_that_is_off_comes_back(compute: str) -> None:
    apps = FakeApps(compute, "UNAVAILABLE")
    keep_on(apps, "game")
    assert apps.calls == ["start game"]
    assert apps.app == "RUNNING"


def test_an_app_left_off_by_a_broken_restart_comes_back() -> None:
    apps = FakeApps(broken_starts=2)
    for _ in range(2):
        with pytest.raises(OSError, match="no machine free"):
            restart(apps, "game")
    keep_on(apps, "game")
    assert apps.app == "RUNNING"


def test_a_crashed_app_is_restarted() -> None:
    apps = FakeApps(app="CRASHED")
    keep_on(apps, "game")
    assert apps.calls == ["stop game", "start game"]


@pytest.mark.parametrize(
    ("compute", "app"),
    [
        ("ACTIVE", "RUNNING"),
        ("ACTIVE", "DEPLOYING"),
        ("STARTING", "UNAVAILABLE"),
        ("STOPPING", "UNAVAILABLE"),
        ("UPDATING", "UNAVAILABLE"),
    ],
)
def test_an_app_that_runs_or_is_changing_is_left_alone(compute: str, app: str) -> None:
    apps = FakeApps(compute, app)
    keep_on(apps, "game")
    assert apps.calls == []


def test_the_check_fails_loudly_when_the_app_can_not_start() -> None:
    with pytest.raises(OSError, match="no machine free"):
        keep_on(FakeApps("STOPPED", "UNAVAILABLE", broken_starts=1), "game")
