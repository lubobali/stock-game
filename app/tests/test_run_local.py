"""The practice copy on our own computer: enough sets for a game, and a label that it is made up."""

from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from clicks import KnowsAll, in_order, to_the_end
from fastapi.testclient import TestClient
from made_up_market import add_ai_results, add_prices, create_market
from psycopg_pool import ConnectionPool
from run_local import LABEL, fill, practice_page
from test_hearts import bots

from stock_app.market import open_levels
from stock_app.progress import Progress
from stock_app.web import create_app


@pytest.fixture
def empty(settings: dict[str, str]) -> Iterator[psycopg.Connection]:
    with psycopg.connect(
        host=settings["PGHOST"],
        user=settings["PGUSER"],
        dbname=settings["PGDATABASE"],
        autocommit=True,
    ) as connection:
        connection.execute("DROP SCHEMA IF EXISTS game CASCADE")
        connection.execute("DROP SCHEMA IF EXISTS market CASCADE")
        yield connection


def levels(connection: psycopg.Connection) -> int:
    ready = open_levels(connection)
    assert ready
    return ready.levels


def test_the_longest_game_can_be_played(
    empty: psycopg.Connection, settings: dict[str, str], pool: ConnectionPool
) -> None:
    """Two lives are lost, and all five levels are passed: that needs seven sets."""
    fill(settings)
    assert levels(empty) == 7
    for level in range(1, 8):
        bots(empty, *[2_000_000 if level < 3 else 1] * 4, level=level)
    games = KnowsAll(pool, in_order)
    games.create_tables()
    seen = {to_the_end(games, "me", step).level for step in range(1, 8)}
    assert seen == set(range(1, 8))
    now = games.position("me")
    assert now
    assert (now.stage, now.finished) == (5, True)


def test_an_older_copy_gets_the_new_sets_once(
    empty: psycopg.Connection, settings: dict[str, str]
) -> None:
    create_market(empty)
    add_prices(empty, "made-up")
    add_ai_results(empty, "made-up")
    assert levels(empty) == 3
    fill(settings)
    assert levels(empty) == 7
    changes = "SELECT changes FROM market.live"
    before = empty.execute(changes).fetchone()
    fill(settings)
    assert empty.execute(changes).fetchone() == before


def test_the_page_says_that_it_is_made_up(
    tmp_path: Path, pool: ConnectionPool, progress: Progress
) -> None:
    games = KnowsAll(pool, in_order)
    here = TestClient(create_app(progress, pool, games, "me", page=practice_page(tmp_path)))
    assert "made up" in LABEL
    assert here.get("/").text.count(LABEL) == 1
    assert LABEL not in TestClient(create_app(progress, pool, games, "me")).get("/").text
