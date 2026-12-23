"""Keep the game online.

app_power.py restart APP             Turn the app off and on. Free Edition stops it after 24 hours.
app_power.py keep_on APP ENDPOINT    Turn the app on if it is off, then check that it works.

Only `restart` may turn the app off. A job that fails sends an email.
"""

import sys
import time
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from databricks.sdk import WorkspaceClient
from lakebase import open_database

OFF = ("STOPPED", "ERROR")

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
) -> None:
    """Turn the app on if it is off. Fail if it doesn't run soon or the saved days can't be read."""
    compute = apps.get(name).compute_status
    if compute.state.value in OFF:
        print(f"{name} is off: {compute.message}")
        try:
            apps.start_and_wait(name, timeout=START_TIME)
        except Exception as error:
            # The nightly restart may have been faster. What counts is if the app runs now.
            print(f"Could not start it: {error}")
    wait_until_it_runs(apps, name, tries, pause)
    print(f"Saved days: {read_progress()}")


def main(what: str, name: str, endpoint: str = "") -> None:
    databricks = WorkspaceClient()

    def read_progress() -> int:
        with open_database(databricks, endpoint) as connection:
            return connection.execute("SELECT count(*) FROM game.finished_days").fetchone()[0]

    if what == "restart":
        restart(databricks.apps, name)
    elif what == "keep_on":
        keep_on(databricks.apps, name, read_progress)
    else:
        raise ValueError(what)


if __name__ == "__main__":
    main(*sys.argv[1:])
