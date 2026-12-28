"""20 wrong answers to the Joker with the real AI: does it say the real reason, like a teacher?

PYTHONPATH=jobs python tools/run_teacher_cases.py PROFILE PAUSE    Asks what is not there yet
PYTHONPATH=jobs python tools/run_teacher_cases.py                  Counts the saved answers

Everything in it is made up, so the answers may be public. A bad answer stays: nothing is asked
again. The goals were fixed before the run. They are in evals/README.md.
"""

import json
import sys
from collections.abc import Sequence
from pathlib import Path
from statistics import median
from time import sleep
from typing import NamedTuple

from databricks.sdk.config import Config

from stock_app.ai import MODEL, Ai, Databricks, sender
from stock_app.cards import WORDS, Card
from stock_app.joker import Missed
from stock_app.teacher import read, teach
from stock_app.why_card import why_card
from stock_app.why_hints import why_hints
from stock_app.why_parts import WhyWrong

FOLDER = Path(__file__).parents[1] / "evals"
CASES, ANSWERS = FOLDER / "teacher_cases.json", FOLDER / "teacher_answers.jsonl"


class TeacherCase(NamedTuple):
    """`names`, `right` and `mine`: the right stock and the one of the player."""

    id: int
    tests: str
    names: list[str]
    kind: str
    company: str | None
    clues: list[list[str]]
    right: list
    mine: list


class Answer(NamedTuple):
    """`text` has the keys, `shown` the numbers. `wrong` is why the page shows our own sentence."""

    case: int
    model: str
    text: str | None
    shown: str | None
    wrong: str | None
    seconds: float


def read_cases() -> list[TeacherCase]:
    return [TeacherCase(**one) for one in json.loads(CASES.read_text())]


def read_answers(file: Path = ANSWERS) -> list[Answer]:
    if not file.exists():
        return []
    return [Answer(**json.loads(line)) for line in file.read_text().splitlines()]


def why_of(case: TeacherCase) -> WhyWrong:
    names = dict(zip("AB", case.names, strict=True))
    both = {"A": case.right, "B": case.mine}
    if case.clues:
        clues = [{"number": number, "look": look} for number, look in case.clues]
        missed = Missed(kind=case.kind, clues=clues, numbers=both, answer="A", given="B")
        return why_hints(missed, names)
    cells = {
        slot: tuple(tuple(one) if isinstance(one, list) else one for one in row)
        for slot, row in both.items()
    }
    return why_card(Card(case.kind, WORDS[case.kind], cells, "A", company=case.company), "B", names)


def run(ai: Ai, pause: float, file: Path, cases: Sequence[TeacherCase]) -> None:
    done = {one.case for one in read_answers(file)}
    for case in cases:
        if case.id in done:
            continue
        why = why_of(case)
        text, wrong, seconds = teach(ai, why)
        shown = read(text, why)[0] if text and wrong is None else None
        answer = Answer(case.id, MODEL, text, shown, wrong, round(seconds, 2))
        with file.open("a") as lines:
            lines.write(json.dumps(answer._asdict()) + "\n")
        print(case.id, wrong or "ok", flush=True)
        sleep(pause)


def points(answers: Sequence[Answer]) -> dict[str, object]:
    return {
        "cases": len(answers),
        "AI text shown": sum(one.wrong is None for one in answers),
        "slow or busy": sum(one.wrong in ("slow", "busy") for one in answers),
        "middle seconds": round(median(one.seconds for one in answers), 1) if answers else None,
    }


if __name__ == "__main__":
    if len(sys.argv) > 1:
        coach = Databricks(sender(Config(profile=sys.argv[1])))
        run(coach, float(sys.argv[2]), ANSWERS, read_cases())
    print(points(read_answers()))
