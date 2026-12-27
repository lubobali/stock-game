"""The 20 cases for the helper are right: the real game and a judge in plain Python agree."""

import hashlib
from math import dist
from pathlib import Path

import psycopg
import pytest
from clicks import in_order
from play_case import Case, Old, name_of, play_case, read_cases
from psycopg_pool import ConnectionPool

from stock_app.facts import Facts, read_facts
from stock_app.game import Games
from stock_app.results import show_result
from stock_app.saves import ended_levels

CASES = read_cases()
# How big a normal step of each number is, and how far away an example may be.
SIZES = {"today": 15, "week": 30, "month": 60, "year": 200, "calm": 7, "high": 100, "busy": 4}
CLOSE = 1.5

LOCKED = "025f0035c756ba8fbe9620bfff1ef40167ee4874404799c8d977d9ec01126a57"


@pytest.fixture
def games(pool: ConnectionPool, market: psycopg.Connection) -> Games:
    games = Games(pool, in_order, rules=2)
    games.create_tables()
    return games


def judge(case: Case, asked: Facts) -> str | None:
    """The right example, without any database."""
    own = {name_of(slot) for slot in "ABCDE"}

    def away(old: Old) -> float:
        numbers = old.numbers(asked)
        return dist(
            [getattr(numbers, name) / size for name, size in SIZES.items()],
            [getattr(asked, name) / size for name, size in SIZES.items()],
        )

    def fits(old: Old) -> bool:
        numbers = old.numbers(asked)
        ways = [(getattr(numbers, name) > 0, getattr(numbers, name) < 0) for name in case.same_way]
        now = [(getattr(asked, name) > 0, getattr(asked, name) < 0) for name in case.same_way]
        return old.ended < 0 and old.name not in own and ways == now and away(old) <= CLOSE

    left = sorted((round(away(old), 9), old.ended, old.name) for old in case.library if fits(old))
    return left[0][2] if left else None


def test_there_are_20_different_cases() -> None:
    assert [case.id for case in CASES] == list(range(1, 21))
    assert len({case.tests for case in CASES}) == 20
    assert {case.why for case in CASES} == {"question", "danger", "bots"}


@pytest.mark.parametrize("case", CASES, ids=lambda case: str(case.id))
def test_the_game_says_the_same(
    games: Games, market: psycopg.Connection, pool: ConnectionPool, case: Case
) -> None:
    now = play_case(games, market, case, "me")
    with pool.connection() as connection:
        result = show_result(connection, now, ended_levels(connection, "me", now.game, now.step))
        assert (result.why, result.day) == (case.why, case.ended)
        lost = [(stock.profit, stock.name) for stock in result.stocks if stock.profit < 0]
        if case.reason == "wrong_answer":
            assert result.question.answer == case.stock
        elif case.reason == "lost_most":
            assert min(lost)[1] == name_of(case.stock)
        else:
            assert lost == []
            assert (case.reason == "never_bought") <= (case.trades == [])
        if case.asks is None:
            assert (case.example, case.library) == (None, [])
            return
        slot, day = case.asks
        asked = read_facts(connection, now.versions.prices, now.level, day)[slot]
    assert judge(case, asked) == case.example


def test_the_cases_are_locked() -> None:
    """If the code does not agree with a case, then the code changes, never the case."""
    file = Path(__file__).parents[1] / "evals" / "cases.json"
    assert hashlib.sha256(file.read_bytes()).hexdigest() == LOCKED
