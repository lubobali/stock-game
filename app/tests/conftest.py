from collections.abc import Iterator

import psycopg
import pytest
from local_postgres import local_postgres
from made_up_market import add_ai_results, add_prices, create_market
from psycopg_pool import ConnectionPool

from stock_app.database import open_pool
from stock_app.game import Games
from stock_app.progress import Progress


@pytest.fixture(scope="session")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, str]]:
    with local_postgres(tmp_path_factory.mktemp("postgres") / "data") as settings:
        yield settings


@pytest.fixture
def pool(settings: dict[str, str]) -> Iterator[ConnectionPool]:
    with open_pool(settings) as pool:
        yield pool


@pytest.fixture
def progress(pool: ConnectionPool) -> Progress:
    """Progress in a real database that is empty before every test."""
    with pool.connection() as connection:
        connection.execute("DROP SCHEMA IF EXISTS game CASCADE")
    progress = Progress(pool)
    progress.create_table()
    return progress


@pytest.fixture
def market(settings: dict[str, str]) -> Iterator[psycopg.Connection]:
    """Three open levels with made-up prices and AI results."""
    with psycopg.connect(
        host=settings["PGHOST"],
        user=settings["PGUSER"],
        dbname=settings["PGDATABASE"],
        autocommit=True,
    ) as connection:
        connection.execute("DROP SCHEMA IF EXISTS game CASCADE")
        connection.execute("DROP SCHEMA IF EXISTS market CASCADE")
        create_market(connection)
        add_prices(connection, "prices-1")
        add_ai_results(connection, "ai-1")
        yield connection


@pytest.fixture
def games(pool: ConnectionPool, market: psycopg.Connection) -> Games:
    """The real game, before anybody has played."""
    games = Games(pool)
    games.create_tables()
    return games
