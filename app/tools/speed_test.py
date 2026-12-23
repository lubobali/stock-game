"""Measure how fast real saves are: 10 made-up players each play all 30 days at the same time.

speed_test.py PROFILE              290 clicks
speed_test.py PROFILE after_sleep  Wait until the database sleeps, then measure one first click

The real web server runs on this computer and saves in the real Lakebase, in a database of its
own (`speed_test`), so no real player is touched. The way from here to Lakebase is longer than
from the app, so the app itself should not be slower. The Databricks login page and proxy in
front of the app are not part of this test. The test database is removed at the end.
"""

import os
import socket
import statistics
import sys
import threading
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import httpx2
import psycopg
import uvicorn
from databricks.sdk import WorkspaceClient

from stock_app.database import open_pool
from stock_app.progress import LAST_DAY, Progress
from stock_app.web import create_app

ENDPOINT = "projects/stock-game/branches/production/endpoints/primary"
DATABASE = "speed_test"
PLAYERS = [f"made-up-{number}" for number in range(1, 11)]


def click(client: httpx2.Client, player: str, day: int) -> tuple[int, float]:
    start = time.perf_counter()
    answer = client.post("/api/next-day", json={"day": day}, headers={"X-Forwarded-User": player})
    return answer.status_code, time.perf_counter() - start


@contextmanager
def server(progress: Progress) -> Iterator[str]:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    web = uvicorn.Server(uvicorn.Config(create_app(progress), port=port, log_level="warning"))
    thread = threading.Thread(target=web.run)
    thread.start()
    while not web.started:
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        web.should_exit = True
        thread.join()


def play(address: str, player: str) -> list[tuple[int, float]]:
    with httpx2.Client(base_url=address, timeout=60) as client:
        return [click(client, player, day) for day in range(1, LAST_DAY)]


def play_all(address: str, settings: dict[str, str], login: dict[str, str]) -> None:
    with ThreadPoolExecutor(len(PLAYERS)) as pool:
        clicks = [one for player in pool.map(lambda p: play(address, p), PLAYERS) for one in player]
    with psycopg.connect(**login, dbname=settings["PGDATABASE"]) as connection:
        rows = connection.execute(
            "SELECT player, count(*), max(day) FROM game.finished_days GROUP BY player"
        ).fetchall()
    times = sorted(seconds for status, seconds in clicks if status == 200)
    print(f"Answers: {dict(Counter(status for status, _ in clicks))}")
    print(f"Players with 29 saved days: {sum(row[1:] == (29, 29) for row in rows)} of 10")
    print(f"Saves under 1 second: {sum(t < 1 for t in times)} of {len(clicks)}")
    print(
        f"Middle {statistics.median(times):.3f} s, 95% under "
        f"{times[int(len(times) * 0.95)]:.3f} s, slowest {times[-1]:.3f} s"
    )


def first_click(address: str, databricks: WorkspaceClient) -> None:
    start = time.monotonic()
    while str(databricks.postgres.get_endpoint(name=ENDPOINT).status.current_state.value) != "IDLE":
        if time.monotonic() - start > 1500:
            raise TimeoutError("The database did not go to sleep")
        time.sleep(15)
    print(f"The database sleeps after {time.monotonic() - start:.0f} s")
    with httpx2.Client(base_url=address, timeout=60) as client:
        print("First click after the sleep: status {}, {:.2f} s".format(*click(client, "early", 1)))
        print("Second click: status {}, {:.2f} s".format(*click(client, "early", 2)))


def main(profile: str, what: str = "play") -> None:
    os.environ["DATABRICKS_CONFIG_PROFILE"] = profile
    databricks = WorkspaceClient()
    login = {
        "host": databricks.postgres.get_endpoint(name=ENDPOINT).status.hosts.host,
        "user": databricks.current_user.me().user_name,
        "password": databricks.postgres.generate_database_credential(endpoint=ENDPOINT).token,
        "sslmode": "require",
    }
    settings = {
        "LAKEBASE_ENDPOINT": ENDPOINT,
        "PGHOST": login["host"],
        "PGUSER": login["user"],
        "PGDATABASE": DATABASE,
        "PGSSLMODE": "require",
    }
    with psycopg.connect(**login, dbname="databricks_postgres", autocommit=True) as admin:
        admin.execute(f"CREATE DATABASE {DATABASE}")  # Stops here if it already exists.
    try:
        with open_pool(settings) as pool:
            progress = Progress(pool)
            progress.create_table()
            with server(progress) as address:
                if what == "after_sleep":
                    first_click(address, databricks)
                else:
                    play_all(address, settings, login)
    finally:
        login["password"] = databricks.postgres.generate_database_credential(
            endpoint=ENDPOINT
        ).token
        with psycopg.connect(**login, dbname="databricks_postgres", autocommit=True) as admin:
            admin.execute(f"DROP DATABASE {DATABASE} WITH (FORCE)")


if __name__ == "__main__":
    main(*sys.argv[1:])
