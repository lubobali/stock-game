"""The Joker comes on days 4, 11 and 21. A game that began by older rules keeps its own days."""

from pathlib import Path

import psycopg
import pytest
from clicks import in_order
from copy_progress import copy_progress
from psycopg_pool import ConnectionPool
from stock_engine.play import Order
from test_game import rows

from stock_app.game import Games
from stock_app.position import Position

ASKED = "SELECT DISTINCT day FROM game.questions ORDER BY day"
RULES = "SELECT game, step, rules FROM game.level_starts ORDER BY game, step"


@pytest.fixture
def new(pool: ConnectionPool, games: Games) -> Games:
    """The real game. Nobody answers by himself here."""
    return Games(pool, in_order)


@pytest.fixture
def before(pool: ConnectionPool, games: Games) -> Games:
    """The app before this change: every game began by rules 2."""
    return Games(pool, in_order, rules=2)


def answer(games: Games, now: Position, *, right: bool = True) -> Position:
    assert now.question
    slot = next(slot for slot in "ABCDE" if (slot == now.question.answer) == right)
    return games.answer("ana", now.step, now.day, slot, now.game)


def finish(games: Games, now: Position) -> tuple[Position, list[int]]:
    """Skips to the end. And the days with a question."""
    days = []
    while not now.finished:
        if now.question:
            days.append(now.day)
            now = answer(games, now)
        now = games.skip("ana", now.step, now.day, now.game)
    return now, days


def test_the_player_sees_the_stocks_first(new: Games, settings: dict[str, str]) -> None:
    now = new.start("ana", 1)
    assert (now.day, now.question) == (1, None)
    now = new.play("ana", 1, 1, [Order("A", "buy", 1)])
    now = new.play("ana", 1, 2, [])
    assert now.question is None
    now = new.play("ana", 1, 3, [])
    assert now.day == 4
    assert now.question
    now, days = finish(new, now)
    assert (now.day, days) == (30, [4, 11, 21])
    assert rows(settings, ASKED) == [(4,), (11,), (21,)]


@pytest.mark.parametrize(("start", "stop"), [(1, 4), (2, 4), (4, 9), (9, 11), (17, 21), (27, 30)])
def test_a_skip_stops_on_the_new_days(new: Games, start: int, stop: int) -> None:
    now = new.start("ana", 1)
    while now.day < start or now.question:
        now = answer(new, now) if now.question else new.play("ana", 1, now.day, [])
    assert new.skip("ana", 1, start).day == stop


def test_an_open_game_goes_on_with_its_own_days(
    before: Games, new: Games, settings: dict[str, str]
) -> None:
    """The app changes while a question of day 1 waits. Also the next try is by the same rules."""
    now = before.start("ana", 1)
    assert now.question
    assert new.position("ana") == now
    now, days = finish(new, now)
    assert (now.day, now.old, days) == (30, False, [1, 11, 21])
    assert new.start("ana", 2).question
    assert rows(settings, RULES) == [(1, 1, 2), (1, 2, 2)]


def test_after_game_over_come_the_new_rules(
    before: Games, new: Games, settings: dict[str, str]
) -> None:
    for step in (1, 2, 3):
        answer(before, before.start("ana", step), right=False)
    assert new.start("ana", 1, 2).question is None
    assert rows(settings, RULES) == [(1, 1, 2), (1, 2, 2), (1, 3, 2), (2, 1, 4)]


def test_a_backup_knows_the_days_of_both_rules(
    before: Games, new: Games, pool: ConnectionPool, tmp_path: Path
) -> None:
    for step in (1, 2, 3):
        answer(before, before.start("ana", step), right=False)
    now = new.start("ana", 1, 2)
    with pool.connection() as connection:
        assert copy_progress(connection, tmp_path).exists()
        finish(new, now)
        assert copy_progress(connection, tmp_path).exists()


def test_a_table_from_before_takes_the_new_day(
    before: Games, new: Games, market: psycopg.Connection, settings: dict[str, str]
) -> None:
    """The live table refuses day 4. Its rows stay as they are."""
    before.start("ana", 1)
    old = rows(settings, "SELECT * FROM game.questions")
    market.execute("ALTER TABLE game.questions DROP CONSTRAINT questions_day_check")
    market.execute(
        "ALTER TABLE game.questions ADD CONSTRAINT questions_day_check CHECK (day IN (1, 11, 21))"
    )
    for _ in range(2):  # The app does this every time it starts.
        new.create_tables()
    assert rows(settings, "SELECT * FROM game.questions") == old
    now = new.start("ben", 1)
    assert new.skip("ben", 1, now.day).question
    with pytest.raises(psycopg.errors.CheckViolation):
        market.execute("UPDATE game.questions SET day = 5")
