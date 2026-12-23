"""Plant seven known bugs in a copy of the solver, one at a time, and see if the tests notice.

python tools/planted_bugs.py     prints a table

A bug counts as caught only if its example gives the wrong answer that we expect, and a test
saw a wrong answer too. Crashes are counted separately and never count as caught.
"""

import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import copytree, ignore_patterns
from types import ModuleType
from typing import NamedTuple
from xml.etree import ElementTree

from stock_engine.game_round import GameRound

ENGINE = Path(__file__).resolve().parent.parent
SOLVER = ENGINE / "src" / "stock_engine" / "best.py"


class Example(NamedTuple):
    """A tiny round in cents."""

    prices: tuple[tuple[int, ...], ...]
    cash: int
    limit: int = 1_000


class Bug(NamedTuple):
    """find is in best.py exactly once, and put replaces it."""

    name: str
    what: str
    find: str
    put: str
    example: Example
    right: str
    wrong: str


BUGS = [
    Bug(
        "Last day",
        "Ignores the price change from the day before the last to the last day",
        "game.prices[day - 1], game.prices[day]",
        "game.prices[day - 1], game.prices[day if day < game.days - 1 else day - 1]",
        Example(((1,), (1,), (2,)), 1),
        "2",
        "1",
    ),
    Bug(
        "One share",
        "Keeps at most one share of each stock per day, and leaves the rest in cash",
        "    return tuple(shares)\n",
        "    return tuple(min(count, 1) for count in shares)\n",
        Example(((1,), (2,), (3,)), 3),
        "9",
        "5",
    ),
    Bug(
        "One stock",
        "Never mixes two stocks on the same day",
        "    # gains[cents] is",
        "    stock, price, _ = max(rising, key=lambda item: money // item[1] * item[2])\n"
        "    return tuple(money // price if s == stock else 0 for s in range(len(today)))\n"
        "    # gains[cents] is",
        Example(((7, 3), (11, 4)), 10),
        "15",
        "14",
    ),
    Bug(
        "Last cent",
        "Never spends exactly all the cash",
        "    left = money\n",
        "    left = money - 1\n",
        Example(((2,), (3,)), 2),
        "3",
        "2",
    ),
    Bug(
        "Lost change",
        "Forgets the cash left after buying",
        "        for count, now, later in zip(held, today, tomorrow, strict=True):\n"
        "            money += count * (later - now)\n",
        "        if any(held):\n"
        "            money = sum(n * later for n, later in zip(held, tomorrow, strict=True))\n",
        Example(((2,), (3,)), 3),
        "4",
        "3",
    ),
    Bug(
        "No reinvesting",
        "Uses only the starting cash each day, not the new total",
        "best_day(money, today, tomorrow)",
        "best_day(min(money, game.start_cash), today, tomorrow)",
        Example(((1,), (2,), (4,)), 1),
        "4",
        "2",
    ),
    Bug(
        "Wrong limit",
        'Says "too big" when the total is exactly at the limit',
        "if money > game.limit:",
        "if money >= game.limit:",
        Example(((1,), (2,)), 1, limit=2),
        "2",
        "too big on day 2",
    ),
]


def plant(code: str, bug: Bug) -> str:
    if code.count(bug.find) != 1:
        raise ValueError(f"this code must be in best.py exactly once: {bug.find!r}")
    return code.replace(bug.find, bug.put)


def answer(code: str, example: Example) -> str:
    """The answer of a solver with this code."""
    solver = ModuleType("planted_solver")
    exec(compile(code, "best.py", "exec"), solver.__dict__)
    names = tuple("ABCDE")[: len(example.prices[0])]
    best = solver.best_play(GameRound(names, example.prices, example.cash, example.limit))
    return f"too big on day {best.day}" if hasattr(best, "day") else str(best.total)


def run_tests(code: str) -> tuple[int, int, int]:
    """Pytest's exit code, how many tests saw a wrong answer, and how many crashed."""
    with tempfile.TemporaryDirectory() as folder:
        copy, report = Path(folder) / "engine", Path(folder) / "report.xml"
        copytree(ENGINE, copy, ignore=ignore_patterns(".*", "__pycache__"))
        (copy / SOLVER.relative_to(ENGINE)).write_text(code)
        command = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
        # Only these tests use the solver. A different choice between equally good answers is no
        # money bug, so those tests don't count here.
        done = subprocess.run(
            [*command, f"--junitxml={report}", "-m", "not tie", "tests/test_best.py"],
            cwd=copy,
            env={"PYTHONPATH": str(copy / "src"), "PATH": "/usr/bin:/bin"},
            capture_output=True,
            check=False,
            timeout=600,
        )
        cases = ElementTree.parse(report).getroot()
    failures = [failure.text or "" for failure in cases.iter("failure")]
    wrong = sum(map(saw_wrong_answer, failures))
    return done.returncode, wrong, len(failures) - wrong + len(list(cases.iter("error")))


def saw_wrong_answer(failure: str) -> bool:
    """True if a test's own comparison failed, or the solver's answer didn't give its own total."""
    last_line = failure.strip().splitlines()[-1]
    in_test = re.fullmatch(r"tests/\S+:\d+: (AssertionError|Failed)", last_line)
    return bool(in_test) or "doesn't give its own total" in failure


def main() -> None:
    code = SOLVER.read_text()
    with ThreadPoolExecutor(4) as pool:
        clean, *results = pool.map(run_tests, [code, *(plant(code, bug) for bug in BUGS)])
    if clean != (0, 0, 0):
        sys.exit("The tests fail without any bug, so this check means nothing")
    print(
        "| Bug | What it does | Example: right | With the bug | Caught | Failed tests | Crashes |"
    )
    print("|---|---|---:|---:|---|---:|---:|")
    for bug, (exit_code, wrong, crashed) in zip(BUGS, results, strict=True):
        seen = answer(plant(code, bug), bug.example)
        if (answer(code, bug.example), seen) != (bug.right, bug.wrong):
            sys.exit(f"{bug.name}: the example doesn't give the answers that we expect")
        caught = "yes" if exit_code == 1 and wrong else "no"
        print(
            f"| {bug.name} | {bug.what} | {bug.right} | {seen} | {caught} | {wrong} | {crashed} |"
        )


if __name__ == "__main__":
    main()
