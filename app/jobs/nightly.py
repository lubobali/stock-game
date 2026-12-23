"""Every night: copy the progress of all players, then turn the app off and on again.

Free Edition stops an app 24 hours after its last start, so we restart it before that.
Usage: nightly.py APP ENDPOINT FOLDER
"""

import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from databricks.sdk import WorkspaceClient


def copy_progress(connection: psycopg.Connection, folder: Path) -> Path:
    """Save the whole table as a new CSV file. Older copies stay."""
    file = folder / f"finished_days_{datetime.now(UTC):%Y-%m-%dT%H%M%S.%fZ}.csv"
    with connection.cursor() as cursor:
        with cursor.copy("COPY game.finished_days TO STDOUT (FORMAT csv, HEADER)") as rows:
            content = b"".join(rows)
        file.write_bytes(content)
        print(f"Copied {cursor.rowcount} finished days to {file}")
    return file


def restart(apps: Any, name: str, tries: int = 60, pause: float = 5) -> None:  # noqa: ANN401
    """Turn the app off and on, and wait until it really runs."""
    if apps.get(name).compute_status.state.value != "STOPPED":
        apps.stop_and_wait(name)
    apps.start_and_wait(name)
    for _ in range(tries):
        state = apps.get(name).app_status.state.value
        if state == "RUNNING":
            print(f"{name} is running again")
            return
        time.sleep(pause)
    raise RuntimeError(f"{name} did not come back: {state}")


def night(copy: Callable[[], object], apps: Any, name: str) -> None:  # noqa: ANN401
    """A failed copy must not keep the game offline, but the job still reports it."""
    try:
        copy()
    finally:
        restart(apps, name)


def main(name: str, endpoint: str, folder: str) -> None:
    databricks = WorkspaceClient()

    def copy() -> None:
        host = databricks.postgres.get_endpoint(name=endpoint).status.hosts.host
        password = databricks.postgres.generate_database_credential(endpoint=endpoint).token
        with psycopg.connect(
            host=host,
            user=databricks.current_user.me().user_name,
            password=password,
            dbname="databricks_postgres",
            sslmode="require",
        ) as connection:
            copy_progress(connection, Path(folder))

    night(copy, databricks.apps, name)


if __name__ == "__main__":
    main(*sys.argv[1:])
