from collections.abc import Iterator

import psycopg
import pytest
from ai_games import all_games, made_up_game, saved, show_prices, shown
from local_postgres import local_postgres

from stock_pipeline import shelf
from stock_pipeline.ai_gate import AI, publish_results, read_market, set_up_results
from stock_pipeline.ai_play import play_again
from stock_pipeline.ai_results import RESULT_COLUMNS, result_tables
from stock_pipeline.publish import MARKET, set_up
from stock_pipeline.shelf import GateError, Live, live_on, name_of, read_rows, save

NOTHING = Live(None, 0)
Tables = dict[str, list[tuple]]


@pytest.fixture(scope="session")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    with local_postgres(tmp_path_factory.mktemp("postgres") / "data") as settings:
        yield settings["PGHOST"]


def connect(server: str) -> psycopg.Connection:
    return psycopg.connect(host=server, user="game", dbname="postgres", autocommit=True)


@pytest.fixture
def database(server: str) -> Iterator[psycopg.Connection]:
    with connect(server) as connection:
        connection.execute("DROP SCHEMA IF EXISTS market CASCADE")
        set_up(connection)
        set_up_results(connection)
        show_prices(connection, (1, 2, 3))
        yield connection


def results(database: psycopg.Connection, levels: tuple[int, ...] = (1, 2)) -> Tables:
    version = live_on(database, MARKET).version
    return result_tables(play_again(*all_games(levels), *read_market(database, version, levels)))


def publish(database: psycopg.Connection, tables: Tables, expected: Live) -> Live:
    return publish_results(database, tables, live_on(database, MARKET), expected)


def test_the_live_prices_come_back_exactly(database: psycopg.Connection) -> None:
    version = live_on(database, MARKET).version
    rounds, best = read_market(database, version, (1, 3))
    assert rounds == {level: made_up_game(level) for level in (1, 3)}
    assert {level: answer.round_id for level, answer in best.items()} == {
        level: game.round_id for level, game in rounds.items()
    }


def test_the_results_go_live_and_a_second_time_changes_nothing(
    database: psycopg.Connection,
) -> None:
    assert shown(database) is None
    tables = results(database)
    first = publish(database, tables, NOTHING)
    assert first == Live(name_of(AI, tables), 1)
    assert shown(database) == first.version
    assert name_of(AI, saved(database, first.version)) == first.version
    assert publish(database, tables, first) == first
    assert len(saved(database, first.version)["ai_results"]) == 2 * 6


def test_more_levels_replace_fewer_but_never_the_other_way(database: psycopg.Connection) -> None:
    few, more = results(database, (1,)), results(database, (1, 2))
    first = publish(database, few, NOTHING)
    second = publish(database, more, first)
    assert second.changes == 2
    with pytest.raises(GateError, match="fewer levels"):
        publish(database, few, second)
    assert live_on(database, AI) == second


def test_nothing_goes_live_without_an_open_level(database: psycopg.Connection) -> None:
    with pytest.raises(GateError, match="no level"):
        publish(database, results(database, (2,)), NOTHING)
    assert live_on(database, AI) == NOTHING


def test_a_late_job_changes_nothing(database: psycopg.Connection) -> None:
    first = publish(database, results(database, (1,)), NOTHING)
    with pytest.raises(GateError, match="another job"):
        publish(database, results(database, (1, 2)), NOTHING)
    assert live_on(database, AI) == first


def test_new_prices_during_the_job_stop_it(database: psycopg.Connection) -> None:
    before, tables = live_on(database, MARKET), results(database)
    show_prices(database, (1, 2, 3), other=3)
    with pytest.raises(GateError, match="prices changed"):
        publish_results(database, tables, before, NOTHING)
    assert live_on(database, AI) == NOTHING


@pytest.mark.parametrize("name", RESULT_COLUMNS)
def test_a_stop_in_the_middle_changes_nothing(
    database: psycopg.Connection, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    first = publish(database, results(database, (1,)), NOTHING)
    more, copy = results(database, (1, 2)), shelf.copy_rows

    def broken(connection: psycopg.Connection, table: str, *rest: object) -> None:
        copy(connection, table, *rest)  # type: ignore[arg-type]
        if table == name:
            raise OSError("connection lost")

    monkeypatch.setattr(shelf, "copy_rows", broken)
    with pytest.raises(OSError, match="connection lost"):
        publish(database, more, first)
    assert live_on(database, AI) == first
    assert not any(saved(database, name_of(AI, more)).values())


def test_results_are_shown_only_with_the_exact_prices_they_were_made_with(
    database: psycopg.Connection,
) -> None:
    tables, prices = results(database), live_on(database, MARKET)
    first = publish(database, tables, NOTHING)
    # One clue is different. The prices of the 30 days and the perfect answers are the same.
    old = {name: read_rows(database, name, MARKET, prices.version) for name in MARKET.columns}
    level, slot, day, trend, *rest = old["level_clues"][0]
    clues = [(level, slot, day, trend + 1, *rest), *old["level_clues"][1:]]
    save(database, MARKET, {**old, "level_clues": clues}, prices, lambda _: None)
    assert shown(database) is None
    # The same results are checked again with these prices, and then they fit.
    second = publish(database, results(database), first)
    assert second == Live(first.version, first.changes + 1)
    assert shown(database) == first.version


def test_old_results_disappear_when_the_prices_of_their_level_change(
    database: psycopg.Connection,
) -> None:
    first = publish(database, results(database, (1, 2)), NOTHING)
    show_prices(database, (1, 2, 3), other=2)
    assert shown(database) is None
    # Level 1 is still right, so it can go live alone although it is fewer.
    second = publish(database, results(database, (1,)), first)
    assert shown(database) == second.version != first.version


def test_results_disappear_when_a_level_has_no_prices(database: psycopg.Connection) -> None:
    publish(database, results(database, (1, 2)), NOTHING)
    show_prices(database, (1,))
    assert shown(database) is None


def test_setting_up_again_keeps_everything(database: psycopg.Connection) -> None:
    first = publish(database, results(database), NOTHING)
    set_up(database)
    set_up_results(database)
    assert live_on(database, AI) == first
    assert shown(database) == first.version


def test_a_database_from_before_the_pairs_shows_nothing_until_the_next_job(
    database: psycopg.Connection,
) -> None:
    first = publish(database, results(database), NOTHING)
    database.execute("DROP VIEW market.ai_shown")
    database.execute("ALTER TABLE market.ai_live DROP COLUMN prices")
    set_up_results(database)
    assert shown(database) is None
    publish(database, results(database), first)
    assert shown(database) == first.version


def test_a_double_row_is_refused_by_the_database(database: psycopg.Connection) -> None:
    for name in RESULT_COLUMNS:
        tables = results(database)
        tables[name] = [*tables[name], tables[name][0]]
        with pytest.raises(GateError, match="UniqueViolation"):
            publish(database, tables, NOTHING)
