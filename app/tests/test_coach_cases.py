"""The 20 cases of each run for the coach are right: the game and a second, simple program agree."""

import hashlib
from fractions import Fraction

import psycopg
import pytest
from clicks import in_order
from made_up_market import NAMES, SLOTS, cents
from play_coach_case import FILES, CoachCase, play_coach_case, read_coach_cases
from psycopg_pool import ConnectionPool

from stock_app.game import Games
from stock_app.position import Position
from stock_app.reasons import find_causes
from stock_app.review import Review, read_review
from stock_app.rules import bots_to_beat
from stock_app.saves import ended_levels

RUNS = {run: read_coach_cases(run) for run in FILES}
CASES = [case for cases in RUNS.values() for case in cases]
IDS = [f"{run}-{case.id}" for run, cases in RUNS.items() for case in cases]
LOCKED = {
    1: "0091a1f4dc78b4faccbb8a06bd8a9f95f97927bd67f52b51cad44ce27c23fd98",
    2: "92ea7049ecdee9f7314f6f0160f3ea89b7b4193b0ceb1f35ffa25540616961cd",
    3: "888dae936c7092c86207e9065dc76152187d6dfe5eb9f8b95b28477f9cbf6dbe",
}


@pytest.fixture
def games(pool: ConnectionPool, market: psycopg.Connection) -> Games:
    games = Games(pool, in_order)
    games.create_tables()
    return games


def tenths(exact: Fraction) -> int:
    """Half goes away from zero."""
    size = int(abs(exact) * 10 + Fraction(1, 2))
    return size if exact > 0 else -size


def review_of(games: Games, market: psycopg.Connection, case: CoachCase) -> tuple[Position, Review]:
    now = play_coach_case(games, market, case, "me")
    end = ended_levels(market, "me", now.game, now.step)[-1]
    assert (end.passed, end.why, now.day) == (False, case.why, case.ended)
    return now, read_review(market, now, end.why, bots_to_beat(now.stage))


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_a_second_program_finds_the_same_facts(
    games: Games, market: psycopg.Connection, case: CoachCase
) -> None:
    """Straight from the made-up prices, without the engine and without a database."""
    _, review = review_of(games, market, case)

    def price(slot: str, day: int) -> int:
        return cents(case.level, SLOTS.index(slot), day)

    money, shares, parts, cash_parts = 1_000_000, dict.fromkeys(SLOTS, 0), {}, []
    paid = dict.fromkeys(SLOTS, 0)
    for day in range(1, case.ended + (case.ended == 30)):
        for on, side, slot, count in case.trades:
            if on == day:
                change = count if side == "buy" else -count
                shares[slot] += change
                money -= change * price(slot, day)
                paid[slot] += change * price(slot, day)
        total = money + sum(count * price(slot, day) for slot, count in shares.items())
        for on, side, slot, _ in case.trades:
            if on == day and side == "buy":
                part = Fraction(100 * shares[slot] * price(slot, day), total)
                parts[slot] = max(parts.get(slot, Fraction(0)), part)
        cash_parts.append(Fraction(100 * money, total))
    assert review.cash == int(sum(cash_parts) / len(cash_parts) + Fraction(1, 2))
    held = {one.name: one for one in review.held}
    assert held.keys() == {NAMES[SLOTS.index(slot)] for slot in parts}
    for slot, part in parts.items():
        one = held[NAMES[SLOTS.index(slot)]]
        days = [on for on, _, name, _ in case.trades if name == slot]
        until = case.ended if shares[slot] else days[-1]
        first, last, end = price(slot, days[0]), price(slot, until), price(slot, case.ended)
        assert one.most == int(part + Fraction(1, 2))
        assert (one.buys[0], one.until) == (days[0], until)
        assert one.profit == shares[slot] * end - paid[slot]
        assert one.moved == tenths(Fraction(100 * (last - first), first))
        later = None if shares[slot] else tenths(Fraction(100 * (end - last), last))
        assert one.later == later


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_the_real_reason_is_the_first_one(
    games: Games, market: psycopg.Connection, case: CoachCase
) -> None:
    _, review = review_of(games, market, case)
    causes = find_causes(review)
    assert causes[0].kind == case.reasons[0]
    if case.stock:
        assert NAMES[SLOTS.index(case.stock)] in causes[0].text


@pytest.mark.parametrize("run", FILES)
def test_there_are_20_different_cases(run: int) -> None:
    cases = RUNS[run]
    assert [case.id for case in cases] == list(range(1, 21))
    assert {case.why for case in cases} == {"question", "danger", "bots"}
    assert len({case.reasons[0] for case in cases}) >= 9


def test_no_case_comes_twice() -> None:
    assert len({case.tests for case in CASES}) == 60
    played = {(case.level, str(case.trades), str(case.wrong), str(case.bots)) for case in CASES}
    assert len(played) == 60


@pytest.mark.parametrize("run", FILES)
def test_the_cases_are_locked(run: int) -> None:
    """If the code does not agree with a case, then the code changes, never the case."""
    assert hashlib.sha256(FILES[run].read_bytes()).hexdigest() == LOCKED[run]
