"""A backup with a broken card is refused. If it came back, its player could not play any more."""

from collections.abc import Callable
from pathlib import Path

import psycopg
import pytest
from clicks import in_order
from copy_progress import BadCopyError, bring_back, check_copy, copy_progress
from psycopg_pool import ConnectionPool
from test_copy_progress import change, connect, empty

from stock_app import cards
from stock_app.game import Games
from stock_app.past import Chart


@pytest.fixture
def copy(games: Games, pool: ConnectionPool, settings: dict[str, str], tmp_path: Path) -> Path:
    """A new question waits for Ana."""
    plain = Games(pool, in_order)
    plain.start("ana", 1)
    assert plain.skip("ana", 1, 1).question.card
    with connect(settings) as connection:
        return copy_progress(connection, tmp_path)


@pytest.mark.parametrize("kind", cards.WORDS)
def test_every_kind_has_the_right_form(copy: Path, kind: cards.Kind) -> None:
    words = cards.WORDS[kind]
    row = tuple((1, -1, 1, 1, 1) if one.look == "steps" else 5 for one in words.columns)
    chart = Chart((3, 1, 2), (0, 1, 2)) if kind == "price chart" else None
    card = cards.save(cards.Card(kind, words, {"A": row, "C": row, "E": row}, "C", chart=chart))
    change(copy, lambda tables: tables["questions"][0].update(kind=kind, answer="C", card=card))
    assert check_copy(copy) == 3


def _card(**new: object) -> Callable[[dict], object]:
    return lambda question: question["card"].update(new)


BROKEN: dict[str, Callable[[dict], object]] = {
    "version": _card(version=7),
    "no version": lambda question: question["card"].pop("version"),
    "no question": _card(question=""),
    "no cells": _card(cells={}),
    "a stock that is not there": _card(cells={"Z": [1, 2, 3]}),
    "a cell is missing": lambda question: next(iter(question["card"]["cells"].values())).pop(),
    "a cell is a word": _card(cells={slot: ["1", 2, 3] for slot in "ABCDE"}),
    "a chart that ends too early": _card(chart={"prices": [1, 2], "marks": [0, 1, 2]}),
    "a chart without marks": _card(chart={"prices": [1, 2]}),
    "the answer is not on the card": lambda question: question["card"]["cells"].pop(
        question["answer"]
    ),
}


@pytest.mark.parametrize("name", BROKEN)
def test_a_broken_card_is_refused(copy: Path, name: str) -> None:
    check_copy(copy)
    change(copy, lambda tables: BROKEN[name](tables["questions"][0]))
    with pytest.raises(BadCopyError, match="card"):
        check_copy(copy)


def test_nothing_comes_back_with_a_broken_card(
    copy: Path, pool: ConnectionPool, settings: dict[str, str]
) -> None:
    change(copy, lambda tables: BROKEN["version"](tables["questions"][0]))
    empty(pool)
    with connect(settings) as connection, pytest.raises(BadCopyError, match="card"):
        bring_back(connection, copy)
    with connect(settings) as connection:
        assert connection.execute("SELECT count(*) FROM game.players").fetchone() == (0,)


def test_the_job_finds_a_broken_card_when_it_copies(
    copy: Path, market: psycopg.Connection, settings: dict[str, str], tmp_path: Path
) -> None:
    market.execute("UPDATE game.questions SET card = jsonb_set(card, '{version}', '7')")
    with connect(settings) as connection, pytest.raises(BadCopyError, match="card"):
        copy_progress(connection, tmp_path)
