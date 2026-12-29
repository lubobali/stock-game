"""The 20 cases for the teacher are locked, and the saved answers are still right today."""

import hashlib
from pathlib import Path

import pytest
from run_teacher_cases import CASES, TeacherCase, points, read_answers, read_cases, run, why_of
from test_teacher import MadeUpAi
from test_why_wrong import is_complete

from stock_app.cards import WORDS
from stock_app.teacher import read

LOCKED = "b9002dda7e388dbc2732cb4b0bbce7901a314062f08d31448bdf1dc8f9618057"
ALL = read_cases()


def test_the_cases_never_change() -> None:
    """They were written before the run. If the code does not agree, the code changes."""
    assert hashlib.sha256(CASES.read_bytes()).hexdigest() == LOCKED
    assert [case.id for case in ALL] == list(range(1, 21))
    assert {case.kind for case in ALL} == {*WORDS, "risk", "detective", "portfolio"}


@pytest.mark.parametrize("case", ALL, ids=lambda case: case.tests)
def test_every_case_has_its_reason(case: TeacherCase) -> None:
    why = why_of(case)
    is_complete(why)
    assert read(why.own, why) == (why.text, None)


def test_nothing_is_asked_twice(tmp_path: Path) -> None:
    file, cases = tmp_path / "answers.jsonl", [ALL[0], ALL[1], ALL[4]]
    good = [why_of(case).own for case in cases]
    # The second case is refused two times, and it stays refused.
    ai = MadeUpAi(f"Nice try! {good[0]}", "Buy it!", "Sell it!")
    run(ai, 0, file, cases[:2])
    run(MadeUpAi(f"Nice try! {good[2]}"), 0, file, cases)
    answers = read_answers(file)
    assert [(one.case, one.wrong) for one in answers] == [(1, None), (2, "missing"), (5, None)]
    assert answers[0].shown == f"Nice try! {why_of(cases[0]).text}"
    assert answers[1].shown is None
    assert points(answers)["AI text shown"] == 2


def test_the_shown_answers_still_pass() -> None:
    cases = {case.id: why_of(case) for case in ALL}
    for one in read_answers():
        if one.wrong is None:
            assert read(one.text, cases[one.case]) == (one.shown, None)


@pytest.mark.parametrize("case", ALL, ids=lambda case: case.tests)
def test_doubled_words_are_cut_for_every_question(case: TeacherCase) -> None:
    """The first words of each piece stand before its key too, one or all of them."""
    why = why_of(case)
    for count in (1, 99):
        twice = why.own
        for one in why.facts:
            words = " ".join(one.form.partition("{")[0].split()[:count])
            twice = twice.replace(f"{{{one.key}}}", f"{words} {{{one.key}}}")
        assert twice != why.own
        assert read(twice, why) == (why.text, None)
