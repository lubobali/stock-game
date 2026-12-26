"""The vector search on a real database, against the same search in plain Python."""

import random
from collections.abc import Iterator
from datetime import date

import psycopg
import pytest
from try_vectors import (
    MOMENTS,
    TODAY,
    Question,
    by_hand,
    clean,
    fill,
    many_moments,
    search,
    slowest,
)

ASKED = Question("week calm", TODAY, (-2, 1, 0))


@pytest.fixture
def database(settings: dict[str, str]) -> Iterator[psycopg.Connection]:
    with psycopg.connect(
        host=settings["PGHOST"],
        user=settings["PGUSER"],
        dbname=settings["PGDATABASE"],
        autocommit=True,
    ) as connection:
        fill(connection, MOMENTS)
        yield connection
        clean(connection)


def test_it_finds_the_three_closest_in_the_right_order(database: psycopg.Connection) -> None:
    # "tie a" and "tie b" are equally far. "tie b" was saved first, but the name decides.
    assert search(database, ASKED) == ["same", "near", "tie a"]


def test_other_hints_never_come_even_if_they_are_closer(database: psycopg.Connection) -> None:
    found = search(database, ASKED._replace(kinds="month busy"))
    assert found == ["other hints", "other hints too"]


def test_nothing_from_today_or_later(database: psycopg.Connection) -> None:
    assert search(database, ASKED._replace(kinds="today high")) == ["yesterday"]
    later = search(database, ASKED._replace(today=date(2020, 1, 1)))
    assert later == ["ends today", "same", "still to come"]


def test_nothing_fits(database: psycopg.Connection) -> None:
    assert search(database, ASKED._replace(kinds="year")) == []
    assert search(database, ASKED._replace(today=date(2010, 1, 4))) == []


def test_a_vector_with_another_length_is_refused(database: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.DataException):
        search(database, ASKED._replace(numbers=(1, 2)))


def test_a_big_library_gives_the_same_as_python(database: psycopg.Connection) -> None:
    dice = random.Random(7)
    library = many_moments(5_000, dice)
    fill(database, library)
    questions = [
        Question(one.kinds, one.ended, one.numbers)
        for one in many_moments(100, dice)
        if one.ended > date(2011, 1, 1)
    ]
    assert len(questions) > 50
    for asked in questions:
        assert search(database, asked) == by_hand(library, asked)
    assert slowest(database, questions) < 1_000


def test_nothing_is_left_behind(database: psycopg.Connection) -> None:
    clean(database)
    left = "SELECT count(*) FROM pg_namespace WHERE nspname = 'vector_try_out'"
    assert database.execute(left).fetchone() == (0,)
