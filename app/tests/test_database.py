import psycopg
import pytest
from psycopg.pq import TransactionStatus

from stock_app.database import open_pool, password_for


def test_no_password_is_needed_on_this_computer() -> None:
    assert password_for({}) is None


def test_it_connects_again_after_the_database_slept(settings: dict[str, str]) -> None:
    with open_pool(settings) as pool:
        with pool.connection() as connection:
            first = connection.info.backend_pid
        with psycopg.connect(
            host=settings["PGHOST"], user="game", dbname="postgres", autocommit=True
        ) as other:
            other.execute("SELECT pg_terminate_backend(%s)", [first])
        with pool.connection() as connection:
            assert connection.execute("SELECT 1").fetchone() == (1,)
            assert connection.info.backend_pid != first


def test_a_missing_setting_stops_the_start() -> None:
    with pytest.raises(KeyError, match="PGHOST"), open_pool({}):
        pass


def test_a_click_makes_no_extra_trips_to_the_database(settings: dict[str, str]) -> None:
    """One statement is saved completely or not at all, so it needs no BEGIN and COMMIT."""
    with open_pool(settings) as pool, pool.connection() as connection:
        connection.execute("SELECT 1")
        assert connection.info.transaction_status == TransactionStatus.IDLE
