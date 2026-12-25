"""Keep the game online.

app_power.py restart APP             Turn the app off and on. Free Edition stops it after 24 hours.
app_power.py keep_on APP ENDPOINT    Turn the app on if it is off, then check that it works.

Only `restart` may turn the app off. A job that fails sends an email.
"""

import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from itertools import islice
from typing import Any

import psycopg
from databricks.sdk import WorkspaceClient
from lakebase import open_database

OFF = ("STOPPED", "ERROR")

# A new level opens only with live prices, their long history, and AI results that fit to them.
CAN_BE_PLAYED = """
SELECT (SELECT count(*) FROM game.days), count(DISTINCT result.level)
FROM market.live AS prices
JOIN market.history_of AS link ON link.prices = prices.version
CROSS JOIN market.ai_shown AS ai
JOIN market.ai_results AS result ON result.version = ai.version
"""

# Together they fit into the time limit of the tasks in databricks.yml. A test checks that.
STOP_TIME = timedelta(minutes=7)
START_TIME = timedelta(minutes=10)
RUN_TIME = 300


def wait_until_it_runs(apps: Any, name: str, tries: int, pause: float) -> None:  # noqa: ANN401
    for _ in range(tries):
        app = apps.get(name)
        compute, state = app.compute_status.state.value, app.app_status.state.value
        if (compute, state) == ("ACTIVE", "RUNNING"):
            print(f"{name} is running")
            return
        time.sleep(pause)
    raise RuntimeError(f"{name} does not run: compute {compute}, app {state}")


def restart(apps: Any, name: str, tries: int = RUN_TIME // 5, pause: float = 5) -> None:  # noqa: ANN401
    """Turn the app off and on, and wait until it really runs. Safe to try again."""
    if apps.get(name).compute_status.state.value not in OFF:
        apps.stop_and_wait(name, timeout=STOP_TIME)
    apps.start_and_wait(name, timeout=START_TIME)
    wait_until_it_runs(apps, name, tries, pause)


def keep_on(
    apps: Any,  # noqa: ANN401
    name: str,
    read_progress: Callable[[], object],
    tries: int = RUN_TIME // 5,
    pause: float = 5,
    *,
    always_read: bool = True,
) -> None:
    """Turn the app on if it is off. Fail if it doesn't run soon or the saved days can't be read.

    Without `always_read`, the saved days are read only after a repair, so the database can sleep.
    """
    compute = apps.get(name).compute_status
    was_off = compute.state.value in OFF
    if was_off:
        print(f"{name} is off: {compute.message}")
        try:
            apps.start_and_wait(name, timeout=START_TIME)
        except Exception as error:
            # The nightly restart may have been faster. What counts is if the app runs now.
            print(f"Could not start it: {error}")
    wait_until_it_runs(apps, name, tries, pause)
    if was_off or always_read:
        print(f"Saved days: {read_progress()}")


def saved_days(connection: psycopg.Connection) -> int:
    """How many days are saved? Fails if nobody could start a level now."""
    days, levels = connection.execute(CAN_BE_PLAYED).fetchone()
    if levels == 0:
        raise RuntimeError("no level is open: the prices and the AI results don't fit together")
    print(f"Open levels: {levels}")
    return days


def told_lately(jobs: Any, job_id: int, now: float) -> bool:  # noqa: ANN401
    """Did a run of this job fail in the last 55 minutes? Databricks sent an email for it."""
    runs = islice(jobs.list_runs(job_id=job_id, completed_only=True, limit=25), 25)
    return any(
        run.state.result_state  # A run that was skipped has none.
        and run.state.result_state.value in ("FAILED", "TIMEDOUT")
        and now - run.end_time / 1000 < 55 * 60
        for run in runs
    )


def look(
    apps: Any,  # noqa: ANN401
    name: str,
    read_progress: Callable[[], object],
    minute: int,
    told: Callable[[], bool],
    tries: int = RUN_TIME // 5,
    pause: float = 5,
) -> None:
    """One look, every 5 minutes. The first one of an hour also reads the saved days.

    Every look tries to repair the app. If it can't, it fails and Databricks sends an email, but
    not if `told` says that there was one a short time ago.
    """
    try:
        keep_on(apps, name, read_progress, tries, pause, always_read=minute < 5)
    except Exception as problem:
        if not told():
            raise
        print(f"Not repaired yet: {problem}")


def main(what: str, name: str, endpoint: str = "", job: str = "") -> None:
    databricks = WorkspaceClient()

    def read_progress() -> int:
        with open_database(databricks, endpoint) as connection:
            return saved_days(connection)

    if what == "restart":
        restart(databricks.apps, name)
    elif what == "keep_on":
        look(
            databricks.apps,
            name,
            read_progress,
            datetime.now(UTC).minute,
            lambda: told_lately(databricks.jobs, int(job), time.time()),
        )
    else:
        raise ValueError(what)


if __name__ == "__main__":
    main(*sys.argv[1:])
