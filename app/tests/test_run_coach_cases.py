"""The program for the coach cases: saves every answer, asks nothing twice and counts right."""

from pathlib import Path

import pytest
from play_coach_case import read_coach_cases
from run_coach_cases import ANSWERS, WAYS, Answer, points, read_answers, run

from stock_app.ai import MODEL, Message, Reply

FOUR = read_coach_cases()[:4]


class NoAnswer:
    asked = 0

    def ask(self, messages: list[Message], tools: list[Message] | None = None) -> Reply:
        self.asked += 1
        if self.asked == 4:
            raise KeyboardInterrupt
        return Reply(None, "busy", 1)


def test_nothing_is_lost_and_nothing_is_asked_twice(tmp_path: Path) -> None:
    file, ai = tmp_path / "answers.jsonl", NoAnswer()
    with pytest.raises(KeyboardInterrupt):
        run(ai, 0, file, FOUR)
    before = read_answers(file)
    assert len(before) == 3
    run(ai, 0, file, FOUR)
    after = read_answers(file)
    assert after[:3] == before
    assert sorted((one.case, one.way) for one in after) == [
        (number, way) for number in range(1, 5) for way in WAYS
    ]
    run(ai, 0, file, FOUR)
    assert ai.asked == 9


def test_only_a_shown_text_counts() -> None:
    def one(case: int, reason: str, wrong: str | None, seconds: float) -> Answer:
        return Answer(case, "first", MODEL, reason, "Hello", wrong, seconds)

    best, other = FOUR[0].reasons[:2]
    answers = [
        one(1, best, None, 1),
        one(1, other, None, 2),
        one(1, "joker", None, 3),
        one(1, best, "number", 4),
        one(1, "", "slow", 6),
    ]
    assert points("first", answers, FOUR) == {
        "cases": 5,
        "AI text used": 3,
        "right reason": 2,
        "best reason": 1,
        "slow or busy": 1,
        "middle seconds": 3,
        "slowest seconds": 6,
    }


@pytest.mark.parametrize("number", ANSWERS)
def test_the_saved_answers_are_complete(number: int) -> None:
    saved = read_answers(ANSWERS[number])
    assert sorted((one.case, one.way) for one in saved) == [
        (case, way) for case in range(1, 21) for way in WAYS
    ]
