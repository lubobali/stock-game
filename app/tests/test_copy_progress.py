"""The nightly copy of all saved games, and bringing one back into an empty database."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import psycopg
import pytest
from clicks import to_the_end
from copy_progress import BadCopyError, bring_back, check_copy, copy_progress
from psycopg_pool import ConnectionPool
from stock_engine.play import Order
from test_hearts import bots

from stock_app.game import Games

STRANGE = "strange \"name\", with\nnew line and 'quotes' \\ é"


def connect(settings: dict[str, str]) -> psycopg.Connection:
    return psycopg.connect(host=settings["PGHOST"], user="game", dbname="postgres")


@pytest.fixture
def copy(games: Games, settings: dict[str, str], tmp_path: Path) -> Path:
    """Ana finished level 1 and is on day 6 of level 2. Another player is on day 2."""
    games.start("ana", 1)
    games.play("ana", 1, 1, [Order("A", "buy", 40), Order("C", "buy", 30)])
    to_the_end(games, "ana", 1)
    games.start("ana", 2)
    games.play("ana", 2, 1, [Order("B", "buy", 12)])
    for day in range(2, 6):
        games.play("ana", 2, day, [])
    games.start(STRANGE, 1)
    games.play(STRANGE, 1, 1, [Order("E", "buy", 1)])
    with connect(settings) as connection:
        return copy_progress(connection, tmp_path)


def empty(pool: ConnectionPool) -> None:
    with pool.connection() as connection:
        connection.execute("DROP SCHEMA game CASCADE")
    Games(pool).create_tables()


def rows(settings: dict[str, str]) -> list[list[tuple]]:
    tables = ("players", "level_starts", "days", "level_results")
    with connect(settings) as connection:
        return [
            sorted(connection.execute(f"SELECT * FROM game.{name}").fetchall(), key=repr)
            for name in tables
        ]


def change(copy: Path, how: Callable[[dict[str, list[dict]]], object]) -> None:
    """Changes a copy, with a fingerprint that fits again."""
    tables = json.loads(copy.read_text())
    how(tables)
    content = json.dumps(tables).encode()
    copy.write_bytes(content)
    copy.with_suffix(".sha256").write_text(hashlib.sha256(content).hexdigest())


def test_a_copy_brings_everything_back_and_the_game_goes_on(
    copy: Path, games: Games, pool: ConnectionPool, settings: dict[str, str]
) -> None:
    before, ana, other = rows(settings), games.position("ana"), games.position(STRANGE)
    assert check_copy(copy) == 29 + 5 + 1
    empty(pool)
    assert games.position("ana") is None
    with connect(settings) as connection:
        assert bring_back(connection, copy) == 35
    assert rows(settings) == before
    assert (games.position("ana"), games.position(STRANGE)) == (ana, other)
    assert games.play("ana", 2, 6, [Order("B", "sell", 12)]).day == 7
    assert [level.level for level in games.levels("ana", 1) if level.finished] == [1]


def test_a_copy_with_two_games_comes_back(
    games: Games,
    market: psycopg.Connection,
    pool: ConnectionPool,
    settings: dict[str, str],
    tmp_path: Path,
) -> None:
    for level in (1, 2, 3):  # Doing nothing beats nobody, so game 1 is lost.
        bots(market, *[2_000_000] * 4, level=level)
        games.start("ana", level)
        for day in range(1, 30, 5):
            games.skip("ana", level, day)
    games.start("ana", 1, 2)
    games.skip("ana", 1, 1, 2)
    before, ana = rows(settings), games.position("ana")
    with connect(settings) as connection:
        file = copy_progress(connection, tmp_path)
    empty(pool)
    with connect(settings) as connection:
        assert bring_back(connection, file) == 3 * 29 + 5
    assert rows(settings) == before
    assert games.position("ana") == ana
    assert games.skip("ana", 1, 6, 2).day == 11


def test_a_copy_from_before_new_games_comes_back(
    copy: Path, games: Games, pool: ConnectionPool, settings: dict[str, str]
) -> None:
    """It has no `step`."""
    before = rows(settings)
    change(copy, lambda tables: [row.pop("step") for row in tables["level_starts"]])
    empty(pool)
    with connect(settings) as connection:
        bring_back(connection, copy)
    assert rows(settings) == before
    assert games.play("ana", 2, 6, []).day == 7


def test_a_copy_never_goes_over_saved_games(
    copy: Path, games: Games, settings: dict[str, str]
) -> None:
    before = rows(settings)
    with connect(settings) as connection, pytest.raises(BadCopyError, match="not empty"):
        bring_back(connection, copy)
    assert rows(settings) == before


@pytest.mark.parametrize(
    "missing",
    [
        "DROP SCHEMA market CASCADE",
        "DELETE FROM market.history_of",
        "DELETE FROM market.ai_results WHERE level = 2",
        "DELETE FROM market.levels WHERE level = 2",
    ],
)
def test_a_copy_needs_the_prices_and_the_bots_of_its_levels(
    copy: Path, pool: ConnectionPool, settings: dict[str, str], missing: str
) -> None:
    empty(pool)
    with connect(settings) as connection:
        connection.execute(missing)
        connection.commit()
        with pytest.raises(BadCopyError, match="prices or bots"):
            bring_back(connection, copy)
    assert rows(settings) == [[], [], [], []]


def test_a_level_without_a_day_is_in_the_copy(
    games: Games, pool: ConnectionPool, settings: dict[str, str], tmp_path: Path
) -> None:
    games.start("ana", 1)
    before = games.position("ana")
    with connect(settings) as connection:
        file = copy_progress(connection, tmp_path)
    empty(pool)
    with connect(settings) as connection:
        assert bring_back(connection, file) == 0
    assert before is not None
    assert games.position("ana") == before


def test_a_second_copy_keeps_the_first(copy: Path, settings: dict[str, str]) -> None:
    with connect(settings) as connection:
        second = copy_progress(connection, copy.parent)
    assert second != copy
    assert check_copy(copy) == check_copy(second) == 35


def test_a_copy_without_players_is_fine(
    games: Games, settings: dict[str, str], tmp_path: Path
) -> None:
    with connect(settings) as connection:
        assert check_copy(copy_progress(connection, tmp_path)) == 0


def test_a_cut_off_copy_is_refused(copy: Path, settings: dict[str, str]) -> None:
    copy.write_bytes(copy.read_bytes()[:-9])
    with pytest.raises(BadCopyError, match="changed or cut off"):
        check_copy(copy)
    with connect(settings) as connection, pytest.raises(BadCopyError, match="changed or cut off"):
        bring_back(connection, copy)


def test_a_copy_that_was_never_finished_is_refused(copy: Path) -> None:
    copy.with_suffix(".sha256").unlink()
    with pytest.raises(BadCopyError, match="never finished"):
        check_copy(copy)


def test_a_missing_day_is_refused_and_older_copies_stay(
    copy: Path, settings: dict[str, str]
) -> None:
    with connect(settings) as connection:
        connection.execute("DELETE FROM game.days WHERE player = 'ana' AND level = 2 AND day = 2")
        with pytest.raises(BadCopyError, match="missing day"):
            copy_progress(connection, copy.parent)
    assert check_copy(copy) == 35
    assert len(list(copy.parent.glob("*.sha256"))) == 1


def test_a_half_written_file_is_never_marked_as_good(
    copy: Path, settings: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    write = Path.write_bytes
    monkeypatch.setattr(Path, "write_bytes", lambda file, content: write(file, content[:-9]))
    with connect(settings) as connection, pytest.raises(BadCopyError, match="changed or cut off"):
        copy_progress(connection, copy.parent)
    assert check_copy(copy) == 35
    assert len(list(copy.parent.glob("*.sha256"))) == 1


def drop_last_result(tables: dict[str, list[dict]]) -> None:
    tables["level_results"].pop()


def result_too_early(tables: dict[str, list[dict]]) -> None:
    tables["level_results"][0]["level"] = 2


def day_without_start(tables: dict[str, list[dict]]) -> None:
    tables["level_starts"] = [row for row in tables["level_starts"] if row["level"] != 2]


def second_game_too_early(tables: dict[str, list[dict]]) -> None:
    tables["level_starts"].append(tables["level_starts"][0] | {"game": 2})


def skipped_level(tables: dict[str, list[dict]]) -> None:
    for name in ("level_starts", "days"):
        for row in tables[name]:
            row["level"] = 3 if row["level"] == 2 else row["level"]
            row.pop("step", None)  # Like a copy from before there were new games.


def unknown_player(tables: dict[str, list[dict]]) -> None:
    tables["players"].pop()


def another_table(tables: dict[str, list[dict]]) -> None:
    tables["other"] = []


@pytest.mark.parametrize(
    "break_it",
    [
        drop_last_result,
        result_too_early,
        day_without_start,
        second_game_too_early,
        skipped_level,
        unknown_player,
        another_table,
    ],
)
def test_tables_that_do_not_fit_together_are_refused(
    copy: Path, break_it: Callable[[dict[str, list[dict]]], None]
) -> None:
    change(copy, break_it)
    with pytest.raises(BadCopyError):
        check_copy(copy)
