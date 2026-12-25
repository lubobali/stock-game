"""Every price of every stock for the long charts: all of it or nothing."""

from collections.abc import Callable, Iterator

import psycopg
import pytest
from local_postgres import local_postgres

from stock_pipeline.fingerprint import HISTORY, version_of
from stock_pipeline.history import check_history, save_history
from stock_pipeline.publish import set_up
from stock_pipeline.shelf import GateError

Rows = list[tuple]


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, str]]:
    with local_postgres(tmp_path_factory.mktemp("postgres") / "data") as settings:
        yield settings


@pytest.fixture
def database(server: dict[str, str]) -> Iterator[psycopg.Connection]:
    with psycopg.connect(
        host=server["PGHOST"], user="game", dbname="postgres", autocommit=True
    ) as connection:
        connection.execute("DROP SCHEMA IF EXISTS market CASCADE")
        set_up(connection)
        for version in ("prices-1", "prices-2"):
            connection.execute("INSERT INTO market.versions (version) VALUES (%s)", [version])
        yield connection


def rows(cents: int = 100) -> Rows:
    return [
        (stock, f"2017-01-0{day}", cents + day, 5 * 10**9)
        for stock in ("AAA", "BBB")
        for day in (3, 4, 5)
    ]


def name(rows: Rows) -> str:
    return version_of({"silver": rows}, HISTORY)


def saved(database: psycopg.Connection, prices: str) -> Rows:
    question = """
        SELECT stock, date::text, cents, volume FROM market.price_history
        JOIN market.history_of ON history = version WHERE prices = %s ORDER BY stock, date
    """
    return database.execute(question, [prices]).fetchall()


def test_the_history_belongs_to_the_prices(database: psycopg.Connection) -> None:
    save_history(database, rows(), name(rows()), "prices-1")
    assert saved(database, "prices-1") == rows()
    assert saved(database, "prices-2") == []


def test_the_same_history_is_saved_once_and_used_by_both(database: psycopg.Connection) -> None:
    for prices in ("prices-1", "prices-2", "prices-1"):
        save_history(database, rows()[::-1], name(rows()), prices)
    assert saved(database, "prices-1") == saved(database, "prices-2") == rows()
    assert database.execute("SELECT count(*) FROM market.price_history").fetchone() == (6,)


def test_a_corrected_history_takes_the_place_of_the_old_one(database: psycopg.Connection) -> None:
    save_history(database, rows(), name(rows()), "prices-1")
    save_history(database, rows(200), name(rows(200)), "prices-1")
    assert saved(database, "prices-1") == rows(200)


@pytest.mark.parametrize(
    "damage",
    [
        list.pop,
        lambda rows: rows.append(rows[0]),
        lambda rows: rows.append(("CCC", *rows[0][1:])),
        lambda rows: rows.__setitem__(0, (*rows[0][:2], rows[0][2] + 1, rows[0][3])),
    ],
)
def test_other_rows_than_the_approved_ones_are_refused(
    database: psycopg.Connection, damage: Callable[[Rows], object]
) -> None:
    wrong = rows()
    damage(wrong)
    with pytest.raises(GateError, match="approved history"):
        check_history(wrong, name(rows()))
    with pytest.raises(GateError, match="approved history"):
        save_history(database, wrong, name(rows()), "prices-1")
    assert saved(database, "prices-1") == []


def test_rows_that_change_while_they_are_saved_stop_everything(
    database: psycopg.Connection,
) -> None:
    database.execute(
        """
        CREATE FUNCTION market.damage() RETURNS trigger LANGUAGE plpgsql AS
            'BEGIN NEW.cents := NEW.cents + 1; RETURN NEW; END';
        CREATE TRIGGER damage BEFORE INSERT ON market.price_history
        FOR EACH ROW EXECUTE FUNCTION market.damage();
        """
    )
    with pytest.raises(GateError, match="approved history"):
        save_history(database, rows(), name(rows()), "prices-1")
    assert database.execute("SELECT count(*) FROM market.price_history").fetchone() == (0,)


def test_an_error_of_the_database_shows_no_price(database: psycopg.Connection) -> None:
    with pytest.raises(GateError, match="ForeignKeyViolation") as problem:
        save_history(database, rows(), name(rows()), "unknown prices")
    assert problem.value.__cause__ is None
    assert database.execute("SELECT count(*) FROM market.price_history").fetchone() == (0,)
