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

# Every level from 1 to the last one, and if it has everything that the game reads: the results of
# 6 players for exactly these prices, 29 days of the 4 AI bots, the clues of 5 stocks, and the
# prices of 5 stocks on 30 days, which must also be in the long history.
LEVELS = """
WITH live AS (
    SELECT prices.version AS prices, link.history, ai.version AS ai
    FROM market.live AS prices
    JOIN market.history_of AS link ON link.prices = prices.version
    CROSS JOIN market.ai_shown AS ai
)
SELECT level, (
    SELECT count(*) FROM market.ai_results AS result
    JOIN market.perfect_answers AS best USING (level, round_id)
    WHERE result.version = live.ai AND best.version = live.prices AND level = number.level
) = 6 AND (
    SELECT count(*) FROM market.ai_days
    WHERE version = live.ai AND level = number.level AND day BETWEEN 1 AND 29
    AND player NOT IN ('Do nothing', 'Random')
) = 4 * 29 AND (
    SELECT count(*) FROM market.level_clues
    WHERE version = live.prices AND level = number.level AND day BETWEEN 1 AND 29
) = 5 * 29 AND (
    SELECT count(*) FROM market.level_prices AS price
    JOIN market.levels AS stock
        ON (stock.version, stock.level, stock.slot) = (price.version, price.level, price.slot)
    JOIN market.price_history AS long
        ON (long.version, long.stock, long.date) = (live.history, stock.stock, price.date)
    WHERE price.version = live.prices AND price.level = number.level
    AND price.day BETWEEN 1 AND 30
    AND long.cents = price.cents
) = 5 * 30
FROM live, generate_series(
    1, (SELECT max(level) FROM market.ai_results WHERE version = live.ai)
) AS number (level)
ORDER BY level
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
    """How many days are saved? Fails if a level can't be played now."""
    days = connection.execute("SELECT count(*) FROM game.days").fetchone()[0]
    levels = connection.execute(LEVELS).fetchall()
    if not levels:
        raise RuntimeError("no level is open: the prices and the AI results don't fit together")
    for level, complete in levels:
        if not complete:
            raise RuntimeError(f"level {level} is not complete: prices, clues or AI bots")
    print(f"Open levels: {len(levels)}")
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
