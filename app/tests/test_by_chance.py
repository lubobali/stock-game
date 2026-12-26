"""The set of stocks is drawn by chance and its rows are mixed. Both stay after a reload."""

from collections.abc import Callable
from random import Random

import psycopg
import pytest
from clicks import KnowsAll, to_the_end
from fastapi.testclient import TestClient
from made_up_market import NAMES, add_ai_results, add_prices
from psycopg_pool import ConnectionPool
from stock_engine.play import Order
from test_hearts import bots

from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.web import create_app

LEVELS = 6


@pytest.fixture
def six_levels(market: psycopg.Connection) -> psycopg.Connection:
    add_prices(market, "prices-6", levels=LEVELS, change=10)
    add_ai_results(market, "ai-6", levels=LEVELS, change=10)
    return market


def by_chance(pool: ConnectionPool, seed: int) -> Games:
    games = KnowsAll(pool, Random(seed).randrange)
    games.create_tables()
    return games


def play(games: Games, player: str, step: int, game: int = 1) -> int:
    """Waits until day 30. Every bot of these sets loses money or not, that is not important."""
    level = games.start(player, step, game).level
    for day in range(1, 30, 5):
        games.skip(player, step, day, game)
    return level


def test_every_set_can_be_the_first_one(
    pool: ConnectionPool, six_levels: psycopg.Connection
) -> None:
    games = by_chance(pool, 1)
    found = [games.start(f"player {n}", 1).level for n in range(120)]
    assert {found.count(level) > 5 for level in range(1, LEVELS + 1)} == {True}


def test_no_set_comes_twice_in_a_game(pool: ConnectionPool, six_levels: psycopg.Connection) -> None:
    """Set 1 costs a heart, the others are passed. So a game with set 1 needs all six."""
    for level in range(1, LEVELS + 1):
        bots(six_levels, *[2_000_000 if level == 1 else 1] * 4, level=level)
    games = by_chance(pool, 2)
    lengths = set()
    for n in range(24):
        found: list[int] = []
        while found.count(1) + 5 > len(found):
            found.append(play(games, f"player {n}", len(found) + 1))
        assert len(set(found)) == len(found)
        lengths.add(len(found))
    assert lengths == {5, 6}


def test_sets_that_the_player_never_saw_come_first(
    pool: ConnectionPool, six_levels: psycopg.Connection
) -> None:
    """The first game is over after 4 sets. The next two are new, the third one can't be."""
    games = by_chance(pool, 3)
    for n in range(8):
        player = f"player {n}"
        first = {play(games, player, step) for step in (1, 2, 3, 4)}
        with pool.connection() as connection:  # Three lost hearts
            connection.execute(
                "UPDATE game.level_results SET passed = false, why = 'bots' WHERE player = %s",
                [player],
            )
        second = [play(games, player, step, 2) for step in (1, 2)]
        assert first.isdisjoint(second)
        third = games.start(player, 3, 2)
        assert third.practice
        assert third.level in first


def test_the_rows_are_mixed_and_every_stock_can_stand_everywhere(
    pool: ConnectionPool, six_levels: psycopg.Connection
) -> None:
    games = by_chance(pool, 4)
    found = [games.start(f"player {n}", 1).rows for n in range(200)]
    # What was saved, not only what was drawn
    assert [games.position(f"player {n}").rows for n in range(200)] == found
    assert {tuple(sorted(rows)) for rows in found} == {("A", "B", "C", "D", "E")}
    for place in range(5):
        there = [rows[place] for rows in found]
        assert all(20 < there.count(slot) < 62 for slot in "ABCDE")


Ask = Callable[[str], dict]


@pytest.fixture
def ask(pool: ConnectionPool, games: Games) -> Ask:
    """The server starts again for every question, so nothing can stay only in its memory."""

    def get(path: str) -> dict:
        app = create_app(Progress(pool), pool, KnowsAll(pool, Random(99).randrange))
        with TestClient(app, headers={"X-Forwarded-User": "ana"}) as client:
            return client.get(f"/api/{path}").json()

    return get


def test_the_rows_stay_after_a_reload_and_every_number_moves_with_its_stock(
    pool: ConnectionPool, games: Games, ask: Ask
) -> None:
    """Every stock has the numbers that it also has without the mixing."""
    games.start("ana", 1)
    games.play("ana", 1, 1, [Order("B", "buy", 7)])
    plain = ask("state")["today"]["stocks"]
    assert [stock["name"] for stock in plain] == list(NAMES)
    with pool.connection() as connection:
        connection.execute("UPDATE game.level_starts SET rows = 'DBEAC'")
    mixed = ask("state")["today"]["stocks"]
    assert mixed == [plain["ABCDE".index(slot)] for slot in "DBEAC"]
    assert mixed[1]["shares"] == 7
    assert ask("state")["today"]["stocks"] == mixed


def test_the_result_has_the_same_rows(pool: ConnectionPool, games: Games, ask: Ask) -> None:
    games.start("ana", 1)
    games.play("ana", 1, 1, [Order("B", "buy", 7), Order("D", "buy", 3)])
    to_the_end(games, "ana", 1)
    plain = ask("result?step=1")["stocks"]
    assert [stock["bought"] for stock in plain] == [0, 7, 0, 3, 0]
    with pool.connection() as connection:
        connection.execute("UPDATE game.level_starts SET rows = 'DBEAC'")
    assert ask("result?step=1")["stocks"] == [plain["ABCDE".index(slot)] for slot in "DBEAC"]


@pytest.mark.parametrize("wrong", ["ABCD", "ABCDD", "ABCDEF", "abcde", ""])
def test_wrong_rows_can_not_be_saved(games: Games, pool: ConnectionPool, wrong: str) -> None:
    games.start("ana", 1)
    with pool.connection() as connection, pytest.raises(psycopg.errors.CheckViolation):
        connection.execute("UPDATE game.level_starts SET rows = %s", [wrong])
