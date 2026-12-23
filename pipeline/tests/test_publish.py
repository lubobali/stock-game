from collections.abc import Iterator

import psycopg
import pytest
from local_postgres import local_postgres

from stock_pipeline import publish as module
from stock_pipeline.checks import CHECKS
from stock_pipeline.publish import (
    TABLES,
    GateError,
    Rows,
    live_version,
    publish,
    set_up,
    version_of,
)

GOOD = dict.fromkeys(CHECKS, 0)


@pytest.fixture(scope="session")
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
        yield connection


def tables(cents: int = 100) -> dict[str, Rows]:
    return {
        "levels": [(1, "A", "AAA", "One, Inc.", "2017-01-03", "2017-02-14")],
        "level_prices": [(1, "A", day, "2017-01-03", cents, 10**12) for day in range(1, 4)],
        "level_clues": [(1, "A", 1, -5, 90, 110, None, 250, "medium")],
        "perfect_answers": [(1, "abc", 10_000_000, "engine-1", 1_100_000)],
        "perfect_orders": [(1, 1, "A", "buy", 3), (1, 2, None, "wait", 0)],
    }


def count(database: psycopg.Connection, table: str) -> int:
    row = database.execute(f"SELECT count(*) FROM market.{table}").fetchone()
    assert row is not None
    return row[0]


def test_the_first_version_goes_live(database: psycopg.Connection) -> None:
    assert live_version(database) is None
    version = publish(database, tables(), GOOD, expected=None)
    assert live_version(database) == version == version_of(tables())
    row = database.execute("SELECT * FROM market.level_clues").fetchone()
    assert row == (version, 1, "A", 1, -5, 90, 110, None, 250, "medium")


def test_the_same_data_again_changes_nothing(database: psycopg.Connection) -> None:
    first = publish(database, tables(), GOOD, expected=None)
    shuffled = {name: rows[::-1] for name, rows in tables().items()}
    assert publish(database, shuffled, GOOD, expected=first) == first
    assert count(database, "level_prices") == 3


def test_an_old_version_stays_and_can_come_back(database: psycopg.Connection) -> None:
    old = publish(database, tables(100), GOOD, expected=None)
    new = publish(database, tables(200), GOOD, expected=old)
    assert (live_version(database), count(database, "level_prices")) == (new, 6)
    assert publish(database, tables(100), GOOD, expected=new) == old
    assert (live_version(database), count(database, "level_prices")) == (old, 6)


@pytest.mark.parametrize(
    "results",
    [
        {},
        {**GOOD, CHECKS[0]: 1},
        dict.fromkeys(CHECKS[1:], 0),
        {**GOOD, "unknown": 0},
        {**GOOD, CHECKS[0]: None},
    ],
)
def test_a_failed_or_missing_check_keeps_the_old_version(
    database: psycopg.Connection, results: dict[str, int]
) -> None:
    old = publish(database, tables(100), GOOD, expected=None)
    with pytest.raises(GateError):
        publish(database, tables(200), results, expected=old)
    assert (live_version(database), count(database, "level_prices")) == (old, 3)


@pytest.mark.parametrize("name", TABLES)
def test_an_empty_or_missing_table_is_refused(database: psycopg.Connection, name: str) -> None:
    with pytest.raises(GateError, match=name):
        publish(database, {**tables(), name: []}, GOOD, expected=None)
    with pytest.raises(GateError, match=name):
        publish(database, {n: r for n, r in tables().items() if n != name}, GOOD, expected=None)
    assert live_version(database) is None


@pytest.mark.parametrize("name", TABLES)
def test_a_table_with_other_levels_is_refused(database: psycopg.Connection, name: str) -> None:
    more = tables()
    more[name] = [*more[name], (2, *more[name][0][1:])]
    with pytest.raises(GateError, match="same levels"):
        publish(database, more, GOOD, expected=None)


def test_an_open_change_is_refused(database: psycopg.Connection) -> None:
    # Inside another change nothing would be saved yet, although publish says so.
    with database.transaction(), pytest.raises(GateError, match="still open"):
        publish(database, tables(), GOOD, expected=None)


def test_an_old_job_that_finishes_late_changes_nothing(database: psycopg.Connection) -> None:
    start = publish(database, tables(100), GOOD, expected=None)
    newer = publish(database, tables(200), GOOD, expected=start)
    with pytest.raises(GateError, match="another job"):
        publish(database, tables(300), GOOD, expected=start)
    assert (live_version(database), count(database, "level_prices")) == (newer, 6)


@pytest.mark.parametrize("table", TABLES)
def test_a_copy_that_stops_in_the_middle_changes_nothing(
    database: psycopg.Connection, monkeypatch: pytest.MonkeyPatch, table: str
) -> None:
    old = publish(database, tables(100), GOOD, expected=None)
    copy = module.copy_rows

    def broken(connection: psycopg.Connection, name: str, *rest: object) -> None:
        copy(connection, name, *rest)  # type: ignore[arg-type]
        if name == table:
            raise OSError("connection lost")

    monkeypatch.setattr(module, "copy_rows", broken)
    with pytest.raises(OSError, match="connection lost"):
        publish(database, tables(200), GOOD, expected=old)
    assert live_version(database) == old
    assert [count(database, name) for name in TABLES] == [len(tables()[name]) for name in TABLES]


def test_a_row_that_changed_on_the_way_is_found(database: psycopg.Connection) -> None:
    database.execute("""
        CREATE FUNCTION market.damage() RETURNS trigger LANGUAGE plpgsql AS
        $$ BEGIN NEW.cents := NEW.cents + 1; RETURN NEW; END $$;
        CREATE TRIGGER damage BEFORE INSERT ON market.level_prices
        FOR EACH ROW EXECUTE FUNCTION market.damage();
    """)
    with pytest.raises(GateError, match="not the same"):
        publish(database, tables(), GOOD, expected=None)
    assert (live_version(database), count(database, "level_prices")) == (None, 0)


def test_other_people_see_only_complete_versions(
    database: psycopg.Connection, server: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    old = publish(database, tables(100), GOOD, expected=None)
    seen = []
    copy = module.copy_rows

    def look(connection: psycopg.Connection, name: str, *rest: object) -> None:
        copy(connection, name, *rest)  # type: ignore[arg-type]
        with psycopg.connect(host=server["PGHOST"], user="game", dbname="postgres") as player:
            seen.append((live_version(player), count(player, "level_prices")))

    monkeypatch.setattr(module, "copy_rows", look)
    publish(database, tables(200), GOOD, expected=old)
    assert seen == [(old, 3)] * len(TABLES)


def test_messages_never_show_a_price(database: psycopg.Connection) -> None:
    double = tables(cents=987_654)
    double["level_prices"] = double["level_prices"] * 2
    with pytest.raises(GateError) as problem:
        publish(database, double, GOOD, expected=None)
    assert "987654" not in str(problem.value)
    assert problem.value.__cause__ is None
    assert problem.value.__suppress_context__
