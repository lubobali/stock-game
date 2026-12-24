import re
from collections.abc import Callable
from datetime import timedelta
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace

import pytest
from app_power import RUN_TIME, START_TIME, STOP_TIME, keep_on, look, restart, told_lately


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

    def stop_and_wait(self, name: str, timeout: timedelta) -> None:
        self.calls.append(f"stop {name}")
        self.compute, self.app = "STOPPED", "UNAVAILABLE"

    def start_and_wait(self, name: str, timeout: timedelta) -> None:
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


def fine() -> None:
    """The saved days can be read."""


def check(apps: FakeApps, read_progress: Callable[[], object] = fine) -> None:
    keep_on(apps, "game", read_progress, tries=3, pause=0)


@pytest.mark.parametrize("compute", ["STOPPED", "ERROR"])
def test_an_app_that_is_off_comes_back(compute: str) -> None:
    apps = FakeApps(compute, "UNAVAILABLE")
    check(apps)
    assert apps.calls == ["start game"]
    assert apps.app == "RUNNING"


def test_an_app_left_off_by_a_broken_restart_comes_back() -> None:
    apps = FakeApps(broken_starts=2)
    for _ in range(2):
        with pytest.raises(OSError, match="no machine free"):
            restart(apps, "game")
    check(apps)
    assert apps.app == "RUNNING"


def test_a_healthy_app_is_left_alone() -> None:
    apps = FakeApps()
    check(apps)
    assert apps.calls == []


@pytest.mark.parametrize(
    ("compute", "app"),
    [
        ("ACTIVE", "UNAVAILABLE"),
        ("ACTIVE", "CRASHED"),
        ("ACTIVE", "DEPLOYING"),
        ("STARTING", "UNAVAILABLE"),
        ("STOPPING", "UNAVAILABLE"),
        ("UPDATING", "UNAVAILABLE"),
    ],
)
def test_an_app_that_stays_stuck_makes_the_check_fail(compute: str, app: str) -> None:
    apps = FakeApps(compute, app)
    with pytest.raises(RuntimeError, match=app):
        check(apps)
    assert apps.calls == []


def test_an_app_that_can_not_start_makes_the_check_fail() -> None:
    with pytest.raises(RuntimeError, match="STOPPED"):
        check(FakeApps("STOPPED", "UNAVAILABLE", broken_starts=1))


def test_a_running_app_without_its_saved_days_makes_the_check_fail() -> None:
    def broken() -> None:
        raise OSError("no database")

    with pytest.raises(OSError, match="no database"):
        check(FakeApps(), broken)


class ChangingApps(FakeApps):
    """Another job changes the app between our looks."""

    def __init__(self, *states: tuple[str, str]) -> None:
        super().__init__(*states[0])
        self.states = list(states)

    def get(self, name: str) -> SimpleNamespace:
        if self.states:
            self.compute, self.app = self.states.pop(0)
        return super().get(name)

    def start_and_wait(self, name: str, timeout: timedelta) -> None:
        self.calls.append(f"start {name}")
        raise OSError("already started by another job")


def test_a_normal_start_or_update_is_not_a_problem() -> None:
    apps = ChangingApps(("STARTING", "UNAVAILABLE"), ("ACTIVE", "DEPLOYING"), ("ACTIVE", "RUNNING"))
    check(apps)
    assert apps.calls == []


@pytest.mark.parametrize("next_state", [("ACTIVE", "RUNNING"), ("STARTING", "UNAVAILABLE")])
def test_the_check_never_stops_an_app_that_the_restart_just_started(
    next_state: tuple[str, str],
) -> None:
    apps = ChangingApps(("STOPPED", "UNAVAILABLE"), next_state, ("ACTIVE", "RUNNING"))
    check(apps)
    assert apps.calls == ["start game"]


def broken() -> None:
    raise OSError("no database")


def never() -> bool:
    return False


def test_a_quick_look_at_a_healthy_app_lets_the_database_sleep() -> None:
    look(FakeApps(), "game", broken, 35, never)


def test_the_saved_days_are_read_once_an_hour() -> None:
    with pytest.raises(OSError, match="no database"):
        look(FakeApps(), "game", broken, 4, never)
    look(FakeApps(), "game", broken, 5, never)


def test_the_saved_days_are_read_after_every_repair(capsys: pytest.CaptureFixture[str]) -> None:
    apps = FakeApps("STOPPED", "UNAVAILABLE")
    look(apps, "game", lambda: 9, 35, never)
    assert apps.calls == ["start game"]
    assert "Saved days: 9" in capsys.readouterr().out


class FakeJobs:
    """The runs of the job that failed. Databricks sends an email for each of them."""

    def __init__(self) -> None:
        self.failed: list[float] = []

    def list_runs(self, **question: object) -> list[SimpleNamespace]:
        assert question == {"job_id": 7, "completed_only": True, "limit": 25}
        states = [("SUCCESS", 0)] + [("FAILED", minute) for minute in self.failed]
        return [
            SimpleNamespace(
                state=SimpleNamespace(result_state=SimpleNamespace(value=state)),
                end_time=int(minute * 60_000),
            )
            for state, minute in states
        ] + [SimpleNamespace(state=SimpleNamespace(result_state=None), end_time=0)]  # Skipped


@pytest.mark.parametrize("length", [1, 4, 6, 10, 15, 20])
def test_an_outage_sends_an_email_at_once_and_then_about_one_an_hour(length: int) -> None:
    apps, jobs = FakeApps("STOPPED", "UNAVAILABLE", broken_starts=999), FakeJobs()
    minute, looks = 605, 0
    while minute < 605 + 12 * 60:
        end = minute + length
        try:
            look(apps, "game", fine, minute % 60, lambda e=end: told_lately(jobs, 7, e * 60), 2, 0)
        except RuntimeError:
            jobs.failed.append(end)
        looks += 1
        minute = (end // 5 + 1) * 5  # A look that comes too early is skipped.
    assert len(apps.calls) == looks
    assert jobs.failed[0] == 605 + length
    waits = [b - a for a, b in pairwise([*jobs.failed, 605 + 12 * 60])]
    assert max(waits) <= 80
    assert min(waits[:-1]) >= 55


def test_an_old_or_a_good_run_is_no_email() -> None:
    jobs = FakeJobs()
    assert not told_lately(jobs, 7, 60)
    jobs.failed = [10]
    assert told_lately(jobs, 7, 60 * 60)
    assert not told_lately(jobs, 7, 66 * 60)


def test_when_the_last_email_is_unknown_there_is_a_new_one() -> None:
    def broken_question() -> bool:
        raise OSError("no answer")

    apps = FakeApps("STOPPED", "UNAVAILABLE", broken_starts=1)
    with pytest.raises(OSError, match="no answer"):
        look(apps, "game", fine, 35, broken_question, tries=2, pause=0)


def test_the_look_is_every_5_minutes_but_not_during_the_nightly_restart() -> None:
    jobs = (Path(__file__).parents[2] / "databricks.yml").read_text()
    nightly, keep = (jobs[jobs.index(f"    {name}:\n") :] for name in ("nightly", "keep_on"))
    cron = r'quartz_cron_expression: "(.*?)"'
    assert re.search(cron, nightly)[1] == "0 0 1,5 * * ?"  # type: ignore[index]
    assert re.search(cron, keep)[1] == "0 0/5 0,2-4,6-23 * * ?"  # type: ignore[index]


def test_every_job_sends_an_email_when_it_fails() -> None:
    bundle = (Path(__file__).parents[2] / "databricks.yml").read_text()
    assert bundle.count("email_notifications: &email_me\n        on_failure: [") == 1
    for name in ("nightly", "keep_on"):
        job = bundle[bundle.index(f"    {name}:\n") :]
        assert "      email_notifications: *email_me\n" in job[: job.index("      tasks:\n")]
    assert "- {{job.id}}" in job.replace('"', "")


def test_all_steps_fit_into_the_time_of_their_task() -> None:
    bundle = (Path(__file__).parents[2] / "databricks.yml").read_text()
    limits = [int(n) for n in re.findall(r"timeout_seconds: (\d+)  # app_power", bundle)]
    assert len(limits) == 2
    assert (STOP_TIME + START_TIME).total_seconds() + RUN_TIME < min(limits)
