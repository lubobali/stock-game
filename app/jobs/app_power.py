"""Keep the game online.

app_power.py restart APP    Turn the app off and on. Free Edition stops an app after 24 hours.
app_power.py keep_on APP    Turn the app on if it is off for any reason. Otherwise do nothing.
"""

import sys
import time
from typing import Any

from databricks.sdk import WorkspaceClient

OFF = ("STOPPED", "ERROR")


def restart(apps: Any, name: str, tries: int = 60, pause: float = 5) -> None:  # noqa: ANN401
    """Turn the app off and on, and wait until it really runs. Safe to try again."""
    if apps.get(name).compute_status.state.value not in OFF:
        apps.stop_and_wait(name)
    apps.start_and_wait(name)
    for _ in range(tries):
        state = apps.get(name).app_status.state.value
        if state == "RUNNING":
            print(f"{name} is running again")
            return
        time.sleep(pause)
    raise RuntimeError(f"{name} did not come back: {state}")


def keep_on(apps: Any, name: str) -> None:  # noqa: ANN401
    """Bring the app back if it is off or crashed. Never disturb a start, stop or update."""
    app = apps.get(name)
    compute, state = app.compute_status.state.value, app.app_status.state.value
    print(f"{name}: compute {compute}, app {state}. {app.compute_status.message}")
    if compute in OFF or (compute == "ACTIVE" and state == "CRASHED"):
        restart(apps, name)


if __name__ == "__main__":
    {"restart": restart, "keep_on": keep_on}[sys.argv[1]](WorkspaceClient().apps, sys.argv[2])
