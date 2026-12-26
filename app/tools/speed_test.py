"""Measure how fast real saves are: 10 made-up players each play a level at the same time.

speed_test.py PROFILE              290 clicks with orders, then the result and My scores
speed_test.py PROFILE after_sleep  Wait until the database sleeps, then measure one first click

The real web server runs on this computer and saves in the real Lakebase, in a database of its
own (`speed_test`) with made-up prices, so no real player is touched. The Databricks login page,
the proxy and the machine of the live app are not part of this test. The test database is removed
at the end.
It fails if a goal is missed.
"""

import math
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
from made_up_market import add_ai_results, add_prices, create_market
from psycopg_pool import ConnectionPool
from solver import solve

from stock_app.database import open_pool
from stock_app.game import Games
from stock_app.market import DAYS
from stock_app.progress import Progress
from stock_app.web import create_app

ENDPOINT = "projects/stock-game/branches/production/endpoints/primary"
DATABASE = "speed_test"
PLAYERS = [f"made-up-{number}" for number in range(1, 11)]


def ask(client: httpx2.Client, player: str, path: str, body: dict | None = None) -> tuple:
    """The status and the seconds of one request."""
    start = time.perf_counter()
    headers = {"X-Forwarded-User": player}
    try:
        answer = (
            client.get(f"/api/{path}", headers=headers)
            if body is None
            else client.post(f"/api/{path}", json=body, headers=headers)
        )
        status = answer.status_code
    except httpx2.HTTPError as error:
        print(f"{player}, {path}: {error}")
        status = 0
    return status, time.perf_counter() - start


def click(client: httpx2.Client, player: str, day: int) -> tuple[int, float]:
    """Buy two stocks on one day, and sell them on the next one. First answer the Joker."""
    state = client.get("/api/state", headers={"X-Forwarded-User": player}).json()
    if question := state["today"]["question"]:
        answer = {"level": 1, "day": day, "slot": solve(question)}
        ask(client, player, "answer", answer)
    side = "buy" if day % 2 else "sell"
    orders = [{"slot": slot, "side": side, "shares": 5} for slot in ("A", "C")]
    return ask(client, player, "play", {"level": 1, "day": day, "orders": orders})


def problems(clicks: list[tuple[int, float]], rows: list[tuple[str, int, int]]) -> list[str]:
    """What is wrong with this run? `rows` are: player, number of saved days, highest saved day."""
    wanted = len(PLAYERS) * (DAYS - 1)
    saved = [seconds for status, seconds in clicks if status == 200]
    fast = sum(seconds < 1 for seconds in saved)
    found = []
    if len(saved) != wanted:
        found.append(f"only {len(saved)} of {wanted} clicks saved")
    if sorted(rows) != sorted((player, DAYS - 1, DAYS - 1) for player in PLAYERS):
        found.append("the saved days are not right")
    if fast < 0.95 * wanted:
        found.append(f"only {fast} of {wanted} saves under 1 second")
    return found


@contextmanager
def server(progress: Progress, pool: ConnectionPool) -> Iterator[str]:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    web = uvicorn.Server(
        uvicorn.Config(create_app(progress, pool, Games(pool, 0)), port=port, log_level="warning")
    )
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
        ask(client, player, "start", {"level": 1})
        return [click(client, player, day) for day in range(1, DAYS)]


def look(address: str) -> list[str]:
    """The two pages that play a finished level again."""
    found = []
    with httpx2.Client(base_url=address, timeout=60) as client:
        for path in ("result?level=1", "scores"):
            status, seconds = ask(client, PLAYERS[0], path)
            print(f"{path}: status {status}, {seconds:.3f} s")
            if status != 200 or seconds >= 2:
                found.append(f"{path} did not come in 2 seconds")
    return found


def play_all(address: str, database: dict[str, str]) -> list[str]:
    with ThreadPoolExecutor(len(PLAYERS)) as pool:
        clicks = [one for player in pool.map(lambda p: play(address, p), PLAYERS) for one in player]
    with psycopg.connect(**database) as connection:
        rows = connection.execute(
            "SELECT player, count(*), max(day) FROM game.days GROUP BY player"
        ).fetchall()
    times = sorted(seconds for status, seconds in clicks if status == 200) or [math.inf]
    print(f"Answers: {dict(Counter(status for status, _ in clicks))}")
    print(f"Players with 29 saved days: {sum(row[1:] == (29, 29) for row in rows)} of 10")
    print(f"Saves under 1 second: {sum(t < 1 for t in times)} of {len(clicks)}")
    print(
        f"Middle {statistics.median(times):.3f} s, 95% under "
        f"{times[int(len(times) * 0.95)]:.3f} s, slowest {times[-1]:.3f} s"
    )
    return problems(clicks, rows) + look(address)


def make_game(progress: Progress, pool: ConnectionPool, database: dict[str, str]) -> None:
    """All tables, with made-up prices."""
    progress.create_table()
    Games(pool).create_tables()
    with psycopg.connect(**database, autocommit=True) as connection:
        create_market(connection)
        add_prices(connection, "made-up", levels=1)
        add_ai_results(connection, "made-up", levels=1)


def first_click(address: str, databricks: WorkspaceClient) -> list[str]:
    with httpx2.Client(base_url=address, timeout=60) as client:
        ask(client, "early", "start", {"level": 1})
    start = time.monotonic()
    while str(databricks.postgres.get_endpoint(name=ENDPOINT).status.current_state.value) != "IDLE":
        if time.monotonic() - start > 1500:
            raise TimeoutError("The database did not go to sleep")
        time.sleep(15)
    print(f"The database sleeps after {time.monotonic() - start:.0f} s")
    with httpx2.Client(base_url=address, timeout=60) as client:
        first, second = click(client, "early", 1), click(client, "early", 2)
    print("First click after the sleep: status {}, {:.2f} s".format(*first))
    print("Second click: status {}, {:.2f} s".format(*second))
    return [] if first[0] == second[0] == 200 else ["a click after the sleep was not saved"]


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
            database = {**login, "dbname": DATABASE}
            make_game(progress, pool, database)
            with server(progress, pool) as address:
                if what == "after_sleep":
                    found = first_click(address, databricks)
                else:
                    found = play_all(address, database)
    finally:
        login["password"] = databricks.postgres.generate_database_credential(
            endpoint=ENDPOINT
        ).token
        with psycopg.connect(**login, dbname="databricks_postgres", autocommit=True) as admin:
            admin.execute(f"DROP DATABASE {DATABASE} WITH (FORCE)")
    sys.exit("FAILED: " + ", ".join(found) if found else 0)


if __name__ == "__main__":
    main(*sys.argv[1:])
