from collections.abc import Iterator

import psycopg
import pytest
from local_postgres import local_postgres

from stock_pipeline import publish as module
from stock_pipeline import shelf
from stock_pipeline.checks import CHECKS
from stock_pipeline.fingerprint import Rows
from stock_pipeline.publish import (
    TABLES,
    GateError,
    Live,
    Tables,
    live,
    set_up,
    version_of,
)

GOOD = [(name, 0) for name in CHECKS]
NOTHING = Live(None, 0)


def publish(
    connection: psycopg.Connection,
    tables: Tables,
    results: list[tuple[str, int | None]],
    expected: Live,
    approved: str | None = None,
) -> Live:
    """Without `approved`, exactly these tables are the approved ones."""
    name = approved or (version_of(tables) if set(tables) == set(TABLES) else "x")
    return module.publish(connection, tables, results, name, expected)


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
    assert live(database) == NOTHING
    version = publish(database, tables(), GOOD, expected=NOTHING)
    assert live(database) == version == Live(version_of(tables()), 1)
    row = database.execute("SELECT * FROM market.level_clues").fetchone()
    assert row == (version.version, 1, "A", 1, -5, 90, 110, None, 250, "medium")


def test_the_same_data_again_changes_nothing(database: psycopg.Connection) -> None:
    first = publish(database, tables(), GOOD, expected=NOTHING)
    shuffled = {name: rows[::-1] for name, rows in tables().items()}
    assert publish(database, shuffled, GOOD, expected=first) == first
    assert count(database, "level_prices") == 3


def test_an_old_version_stays_and_can_come_back(database: psycopg.Connection) -> None:
    old = publish(database, tables(100), GOOD, expected=NOTHING)
    new = publish(database, tables(200), GOOD, expected=old)
    assert (live(database), count(database, "level_prices")) == (new, 6)
    assert publish(database, tables(100), GOOD, expected=new) == Live(old.version, 3)
    assert count(database, "level_prices") == 6


@pytest.mark.parametrize(
    "results",
    [
        [],
        [(CHECKS[0], 1), *GOOD[1:]],
        GOOD[1:],
        [*GOOD, ("unknown", 0)],
        [(CHECKS[0], None), *GOOD[1:]],
        [(CHECKS[0], 1), *GOOD],  # Bad first, and good later
        [*GOOD, GOOD[0]],
    ],
)
def test_a_failed_or_missing_check_keeps_the_old_version(
    database: psycopg.Connection, results: list[tuple[str, int | None]]
) -> None:
    old = publish(database, tables(100), GOOD, expected=NOTHING)
    with pytest.raises(GateError):
        publish(database, tables(200), results, expected=old)
    assert (live(database), count(database, "level_prices")) == (old, 3)


@pytest.mark.parametrize("name", TABLES)
def test_an_empty_or_missing_table_is_refused(database: psycopg.Connection, name: str) -> None:
    with pytest.raises(GateError, match=name):
        publish(database, {**tables(), name: []}, GOOD, expected=NOTHING)
    with pytest.raises(GateError, match=name):
        publish(database, {n: r for n, r in tables().items() if n != name}, GOOD, expected=NOTHING)
    assert live(database) == NOTHING


@pytest.mark.parametrize("name", TABLES)
def test_a_table_with_other_levels_is_refused(database: psycopg.Connection, name: str) -> None:
    more = tables()
    more[name] = [*more[name], (2, *more[name][0][1:])]
    with pytest.raises(GateError, match="same levels"):
        publish(database, more, GOOD, expected=NOTHING)


def test_rows_that_are_not_the_approved_rows_are_refused(database: psycopg.Connection) -> None:
    old = publish(database, tables(100), GOOD, expected=NOTHING)
    approved = version_of(tables(200))
    for name in TABLES:
        less = {**tables(200), name: [*tables(200)[name], tables(200)[name][0]]}
        with pytest.raises(GateError, match="not the approved"):
            publish(database, less, GOOD, old, approved)
    assert (live(database), count(database, "level_prices")) == (old, 3)


def test_fewer_levels_never_replace_more(database: psycopg.Connection) -> None:
    more = {name: [*rows, *[(2, *row[1:]) for row in rows]] for name, rows in tables(100).items()}
    small = publish(database, tables(100), GOOD, expected=NOTHING)
    big = publish(database, more, GOOD, expected=small)
    with pytest.raises(GateError, match="fewer levels"):
        publish(database, tables(100), GOOD, expected=big)
    assert live(database) == big


def test_the_highest_possible_clues_fit(database: psycopg.Connection) -> None:
    highest = tables()
    highest["level_clues"] = [
        (1, "A", 1, 9_999_990_000, 1, 1_000_000, 10**15, 9_999_990_000, "high")
    ]
    publish(database, highest, GOOD, expected=NOTHING)


def test_an_unknown_name_of_a_check_is_not_shown(database: psycopg.Connection) -> None:
    with pytest.raises(GateError, match="1 not expected") as problem:
        publish(database, tables(), [*GOOD, ("secret", 0)], expected=NOTHING)
    assert "secret" not in str(problem.value)


def test_an_old_job_is_refused_after_a_change_and_back(database: psycopg.Connection) -> None:
    start = publish(database, tables(100), GOOD, expected=NOTHING)
    other = publish(database, tables(200), GOOD, expected=start)
    back = publish(database, tables(100), GOOD, expected=other)
    assert back.version == start.version
    with pytest.raises(GateError, match="another job"):
        publish(database, tables(300), GOOD, expected=start)
    assert live(database) == back


def test_an_open_change_is_refused(database: psycopg.Connection) -> None:
    # Inside another change nothing would be saved yet, although publish says so.
    with database.transaction(), pytest.raises(GateError, match="still open"):
        publish(database, tables(), GOOD, expected=NOTHING)


def test_an_old_job_that_finishes_late_changes_nothing(database: psycopg.Connection) -> None:
    start = publish(database, tables(100), GOOD, expected=NOTHING)
    newer = publish(database, tables(200), GOOD, expected=start)
    with pytest.raises(GateError, match="another job"):
        publish(database, tables(300), GOOD, expected=start)
    assert (live(database), count(database, "level_prices")) == (newer, 6)


@pytest.mark.parametrize("table", TABLES)
def test_a_copy_that_stops_in_the_middle_changes_nothing(
    database: psycopg.Connection, monkeypatch: pytest.MonkeyPatch, table: str
) -> None:
    old = publish(database, tables(100), GOOD, expected=NOTHING)
    copy = shelf.copy_rows

    def broken(connection: psycopg.Connection, name: str, *rest: object) -> None:
        copy(connection, name, *rest)  # type: ignore[arg-type]
        if name == table:
            raise OSError("connection lost")

    monkeypatch.setattr(shelf, "copy_rows", broken)
    with pytest.raises(OSError, match="connection lost"):
        publish(database, tables(200), GOOD, expected=old)
    assert live(database) == old
    assert [count(database, name) for name in TABLES] == [len(tables()[name]) for name in TABLES]


def test_a_row_that_changed_on_the_way_is_found(database: psycopg.Connection) -> None:
    database.execute("""
        CREATE FUNCTION market.damage() RETURNS trigger LANGUAGE plpgsql AS
        $$ BEGIN NEW.cents := NEW.cents + 1; RETURN NEW; END $$;
        CREATE TRIGGER damage BEFORE INSERT ON market.level_prices
        FOR EACH ROW EXECUTE FUNCTION market.damage();
    """)
    with pytest.raises(GateError, match="not the same"):
        publish(database, tables(), GOOD, expected=NOTHING)
    assert (live(database), count(database, "level_prices")) == (NOTHING, 0)


def test_other_people_see_only_complete_versions(
    database: psycopg.Connection, server: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    old = publish(database, tables(100), GOOD, expected=NOTHING)
    seen = []
    copy = shelf.copy_rows

    def look(connection: psycopg.Connection, name: str, *rest: object) -> None:
        copy(connection, name, *rest)  # type: ignore[arg-type]
        with psycopg.connect(host=server["PGHOST"], user="game", dbname="postgres") as player:
            seen.append((live(player), count(player, "level_prices")))

    monkeypatch.setattr(shelf, "copy_rows", look)
    publish(database, tables(200), GOOD, expected=old)
    assert seen == [(old, 3)] * len(TABLES)


def test_messages_never_show_a_price(database: psycopg.Connection) -> None:
    double = tables(cents=987_654)
    double["level_prices"] = double["level_prices"] * 2
    with pytest.raises(GateError) as problem:
        publish(database, double, GOOD, expected=NOTHING)
    assert "987654" not in str(problem.value)
    assert problem.value.__cause__ is None
    assert problem.value.__suppress_context__
