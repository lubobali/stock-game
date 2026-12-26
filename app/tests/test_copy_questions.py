"""The backup knows the questions of the Joker, the mixed rows and the reason of a lost level."""

import json
from collections.abc import Callable
from pathlib import Path

import psycopg
import pytest
from clicks import in_order
from copy_progress import BadCopyError, bring_back, check_copy, copy_progress
from psycopg_pool import ConnectionPool
from test_copy_progress import change, connect, empty

from stock_app.game import Games

pytestmark = pytest.mark.cash_is_fine

Tables = dict[str, list[dict]]
QUESTION = """
INSERT INTO game.questions (player, game, level, day, kind, clues, answer, given, answered_at)
SELECT 'ana', 1, %s, %s, 'detective', '[["week", "fell"], ["calm", "lowest"]]', 'B', %s,
    CASE WHEN %s::text IS NULL THEN NULL ELSE now() END
"""
ALL = "SELECT to_jsonb(t)::text FROM game.{} AS t ORDER BY 1"


def rows(connection: psycopg.Connection) -> dict[str, list[str]]:
    names = ("players", "level_starts", "days", "questions", "level_results")
    return {name: [r[0] for r in connection.execute(ALL.format(name))] for name in names}


@pytest.fixture
def saved(games: Games, market: psycopg.Connection) -> psycopg.Connection:
    """Try 1 is passed. Try 2 is lost by a wrong answer on day 11. Try 3 waits for an answer."""
    games.start("ana", 1)
    for day in range(1, 30, 5):
        games.skip("ana", 1, day)
    games.start("ana", 2)
    for day in (1, 6):
        games.skip("ana", 2, day)
    market.execute("INSERT INTO game.level_results VALUES ('ana', 1, 2, 1012345)")
    games.start("ana", 3)
    market.execute("UPDATE game.level_starts SET rules = 2, rows = 'DBEAC'")
    market.execute(
        "UPDATE game.level_results"
        " SET passed = (level = 1), why = CASE WHEN level = 2 THEN 'question' END"
    )
    asked = [(1, 1, "B"), (1, 11, "B"), (1, 21, "B"), (2, 1, "B"), (2, 11, "C"), (3, 1, None)]
    for level, day, given in asked:
        market.execute(QUESTION, [level, day, given, given])
    return market


@pytest.fixture
def copy(saved: psycopg.Connection, settings: dict[str, str], tmp_path: Path) -> Path:
    with connect(settings) as connection:
        return copy_progress(connection, tmp_path)


def test_everything_comes_back(
    copy: Path, saved: psycopg.Connection, pool: ConnectionPool, settings: dict[str, str]
) -> None:
    before = rows(saved)
    assert len(before["questions"]) == 6
    empty(pool)
    with connect(settings) as connection:
        assert bring_back(connection, copy) == 29 + 10
    assert rows(saved) == before


def test_a_copy_from_before_the_questions_comes_back(
    games: Games,
    market: psycopg.Connection,
    pool: ConnectionPool,
    settings: dict[str, str],
    tmp_path: Path,
) -> None:
    """It has no such table and no such columns. Its levels are from rules 1, in the old order."""
    games.start("ana", 1)
    for day in range(1, 30, 5):
        games.skip("ana", 1, day)
    before = rows(market)
    with connect(settings) as connection:
        copy = copy_progress(connection, tmp_path)

    def older(tables: Tables) -> None:
        del tables["questions"]
        for row in tables["level_starts"]:
            del row["rules"], row["rows"]
        for row in tables["level_results"]:
            del row["passed"], row["why"]

    change(copy, older)
    empty(pool)
    with connect(settings) as connection:
        assert bring_back(connection, copy) == 29
    assert rows(market) == before
    assert json.loads(before["level_starts"][0])["rules"] == 1


def test_a_new_game_may_start_after_an_open_level_of_older_rules(
    games: Games, market: psycopg.Connection, settings: dict[str, str], tmp_path: Path
) -> None:
    games.start("ana", 1)
    market.execute(
        "INSERT INTO game.level_starts (player, game, level, step, prices, ai, engine, rules)"
        " SELECT player, 2, 2, 1, prices, ai, engine, 2 FROM game.level_starts"
    )
    market.execute(QUESTION.replace("'ana', 1", "'ana', 2"), [2, 1, None, None])
    with connect(settings) as connection:
        file = copy_progress(connection, tmp_path)
        assert check_copy(file) == 0

        def same_rules(tables: Tables) -> None:
            tables["level_starts"][1]["rules"] = 1
            tables["questions"].clear()

        change(file, same_rules)
        with pytest.raises(BadCopyError, match="before game 1 was over"):
            check_copy(file)


def test_the_danger_line_comes_before_the_question(copy: Path) -> None:
    """Try 2 falls below the line on day 11. So the Joker asks nothing on that day."""

    def fallen(tables: Tables) -> None:
        tables["questions"].remove(next(filter(_of(2, 11), tables["questions"])))
        tables["level_results"][1].update(why="danger", total=949_999)

    change(copy, fallen)
    assert check_copy(copy) == 39
    change(copy, lambda tables: tables["level_results"][1].update(why="bots"))
    with pytest.raises(BadCopyError):
        check_copy(copy)


def _of(level: int, day: int) -> Callable[[dict], bool]:
    return lambda row: (row["level"], row["day"]) == (level, day)


def no_such_level(tables: Tables) -> None:
    tables["questions"][0]["level"] = 9


def played_without_an_answer(tables: Tables) -> None:
    next(filter(_of(1, 11), tables["questions"]))["given"] = None


def played_after_a_wrong_answer(tables: Tables) -> None:
    next(filter(_of(1, 11), tables["questions"]))["given"] = "A"


def asked_before_its_day(tables: Tables) -> None:
    tables["questions"].append(tables["questions"][-1] | {"level": 3, "day": 11})


def a_question_is_missing(tables: Tables) -> None:
    tables["questions"].remove(next(filter(_of(1, 21), tables["questions"])))


def lost_by_a_question_that_was_right(tables: Tables) -> None:
    next(filter(_of(2, 11), tables["questions"]))["given"] = "B"


def finished_but_not_judged(tables: Tables) -> None:
    tables["level_results"][0]["passed"] = None


def two_kinds_of_rules_in_one_game(tables: Tables) -> None:
    tables["level_starts"][-1]["rules"] = 1
    tables["questions"].pop()  # Rules 1 have no questions.


def a_question_too_much(tables: Tables) -> None:
    tables["questions"].append(tables["questions"][0] | {"level": 9})


def open_after_a_wrong_answer(tables: Tables) -> None:
    tables["questions"][-1]["given"] = "A"


def lost_by_a_question_but_all_were_right(tables: Tables) -> None:
    tables["level_results"][0].update(passed=False, why="question")


def the_bots_were_counted_before_day_30(tables: Tables) -> None:
    next(filter(_of(2, 11), tables["questions"]))["given"] = "B"
    tables["level_results"][1].update(why="bots", total=949_999)


def fallen_with_a_profit(tables: Tables) -> None:
    tables["questions"].remove(next(filter(_of(2, 11), tables["questions"])))
    tables["level_results"][1]["why"] = "danger"


@pytest.mark.parametrize(
    "break_it",
    [
        no_such_level,
        played_without_an_answer,
        played_after_a_wrong_answer,
        asked_before_its_day,
        a_question_is_missing,
        lost_by_a_question_that_was_right,
        finished_but_not_judged,
        two_kinds_of_rules_in_one_game,
        a_question_too_much,
        open_after_a_wrong_answer,
        lost_by_a_question_but_all_were_right,
        the_bots_were_counted_before_day_30,
        fallen_with_a_profit,
    ],
)
def test_questions_that_do_not_fit_are_refused(
    copy: Path, break_it: Callable[[Tables], None]
) -> None:
    check_copy(copy)
    change(copy, break_it)
    with pytest.raises(BadCopyError):
        check_copy(copy)


@pytest.mark.parametrize(
    "wrong",
    [
        "UPDATE game.level_results SET passed = true, why = 'bots'",
        "UPDATE game.level_results SET passed = false, why = NULL",
        "UPDATE game.level_results SET passed = NULL, why = 'bots'",
        "UPDATE game.level_results SET passed = false, why = 'luck'",
        "UPDATE game.questions SET day = 12 WHERE day = 11",
        "UPDATE game.questions SET answer = 'F'",
        "UPDATE game.questions SET given = NULL",
    ],
)
def test_the_database_refuses_what_can_not_be(saved: psycopg.Connection, wrong: str) -> None:
    with pytest.raises(psycopg.errors.CheckViolation):
        saved.execute(wrong)


def test_the_tables_can_be_made_again(saved: psycopg.Connection, pool: ConnectionPool) -> None:
    """The app does it at every start."""
    before = rows(saved)
    Games(pool, 0, in_order).create_tables()
    assert rows(saved) == before
