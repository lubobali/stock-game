"""The program for the 20 cases: saves every answer, asks nothing twice and counts right."""

from pathlib import Path

import pytest
from play_case import FILE, read_cases
from run_cases import Answer, points, read_answers, right_example, right_mistake, run

from stock_app.ai import Message, Reply
from stock_app.lesson import WITHOUT_STOCK

GOOD = "Harbor Coffee cost you $648.00. Old Mill Paper rose 3.1%."


class NoAnswer:
    asked = 0

    def ask(self, messages: list[Message], tools: list[Message] | None = None) -> Reply:
        self.asked += 1
        if self.asked == 7:
            raise KeyboardInterrupt
        return Reply(None, "busy", 1)


def test_nothing_is_lost_and_nothing_is_asked_twice(tmp_path: Path) -> None:
    file, ai = tmp_path / "answers.jsonl", NoAnswer()
    with pytest.raises(KeyboardInterrupt):
        run(ai, 0, file)
    before = read_answers(file)
    assert len(before) == 6
    run(ai, 0, file)
    after = read_answers(file)
    assert after[:6] == before
    assert sorted((one.case, one.way) for one in after) == [
        (number, way) for number in range(1, 21) for way in ("agent", "simple")
    ]
    assert ai.asked == 41
    run(ai, 0, file)
    assert ai.asked == 41


@pytest.mark.parametrize(
    ("number", "text", "mistake", "example"),
    [
        (13, GOOD, True, True),
        (13, GOOD.replace("Harbor Coffee", "Bluebird Air"), False, True),
        (13, "Harbor Coffee cost you $648.00.", True, False),
        (13, GOOD.replace("Old Mill Paper", "Red River Rail"), True, False),
        (13, f"{GOOD} Red River Rail rose.", True, False),
        (3, "The right answer was Summit Software.", True, True),
        (3, "The right answer was Summit Software. Red River Rail rose.", True, False),
        (17, WITHOUT_STOCK["never_bought"], True, True),
        (17, WITHOUT_STOCK["bots_better"], False, True),
    ],
)
def test_what_is_right(number: int, text: str, mistake: bool, example: bool) -> None:
    case = read_cases()[number - 1]
    assert (right_mistake(case, text), right_example(case, text)) == (mistake, example)


def test_the_points() -> None:
    def one(case: int, text: str | None, wrong: str | None, seconds: float) -> Answer:
        return Answer(case, "agent", "model", text, wrong, seconds, [])

    answers = [
        one(13, GOOD, None, 2),
        one(14, "Old Mill Paper rose.", None, 1),
        one(15, GOOD, "number", 4),  # Not shown, so no point.
        one(16, None, "busy", 9),
        Answer(13, "simple", "model", GOOD, None, 1, []),
    ]
    assert points("agent", answers) == {
        "cases": 4,
        "AI text used": 2,
        "right mistake": 1,
        "right example": 2,
        "points": 1,
        "slow or busy": 1,
        "middle seconds": 3,
        "slowest seconds": 9,
    }


def test_the_published_numbers() -> None:
    """The table of the README is what the program counts, and no answer is missing."""
    answers, readme = read_answers(), (FILE.parent / "README.md").read_text()
    simple, agent = points("simple", answers), points("agent", answers)
    assert len(answers) == 40
    assert len({(one.case, one.way) for one in answers}) == 40
    end = " (right mistake and right example, shown on the page)"
    assert f"| Points{end} | {simple['points']} of 20 | {agent['points']} of 20 |" in readme
    for name, key in [("AI text used",) * 2, ("Slow or busy", "slow or busy")]:
        assert f"| {name} | {simple[key]} | {agent[key]} |" in readme
    for name, key in [("Middle time", "middle seconds"), ("Slowest time", "slowest seconds")]:
        assert f"| {name} | {simple[key]} s | {agent[key]} s |" in readme
