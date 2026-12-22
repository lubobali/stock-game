"""Plant seven known bugs in a copy of the solver, one at a time, and see if the tests notice.

python tools/planted_bugs.py     prints a table

A bug counts as caught only if a test saw a wrong answer. A crash or a syntax error doesn't.
The first row has no bug, and there every test must pass.
"""

import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent

# Name, what it does, the code to find in best.py, and the code to put there.
BUGS = [
    ("No bug", "The real solver", "", ""),
    (
        "Last day",
        "Ignores the price change from the day before the last to the last day",
        "game.prices[day - 1], game.prices[day]",
        "game.prices[day - 1], game.prices[day if day < game.days - 1 else day - 1]",
    ),
    (
        "One share",
        "Buys at most one share of each stock per day",
        "    return tuple(shares)\n",
        "    return tuple(min(count, 1) for count in shares)\n",
    ),
    (
        "One stock",
        "Never mixes two stocks on the same day",
        "    # gains[cents] is",
        "    stock, price, _ = max(rising, key=lambda item: money // item[1] * item[2])\n"
        "    return tuple(money // price if s == stock else 0 for s in range(len(today)))\n"
        "    # gains[cents] is",
    ),
    (
        "Last cent",
        "Never spends exactly all the cash",
        "    left = money\n",
        "    left = money - 1\n",
    ),
    (
        "Lost change",
        "Forgets the cash left after buying",
        "        for count, now, later in zip(held, today, tomorrow, strict=True):\n"
        "            money += count * (later - now)\n",
        "        if any(held):\n"
        "            money = sum(n * later for n, later in zip(held, tomorrow, strict=True))\n",
    ),
    (
        "No reinvesting",
        "Uses only the starting cash each day, not the new total",
        "best_day(money, today, tomorrow)",
        "best_day(min(money, game.start_cash), today, tomorrow)",
    ),
    (
        "Wrong limit",
        'Says "too big" when the total is exactly at the limit',
        "if money > game.limit:",
        "if money >= game.limit:",
    ),
]
# How pytest shows a wrong answer: a failed comparison, or the solver's check of its own total.
WRONG_ANSWER = re.compile(r"^AssertionError|^assert |DID NOT RAISE|doesn't give its own total")


def try_bug(find: str, put: str) -> tuple[int, list[str], list[str]]:
    """Pytest's exit code, the tests that saw a wrong answer, and the tests that crashed."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "engine"
        shutil.copytree(ENGINE, copy, ignore=shutil.ignore_patterns(".*", "__pycache__"))
        solver = copy / "src" / "stock_engine" / "best.py"
        code = solver.read_text()
        if find:
            if code.count(find) != 1:
                raise ValueError(f"this code must be in best.py exactly once: {find!r}")
            solver.write_text(code.replace(find, put))
        # Only these tests use the solver.
        command = [sys.executable, "-B", "-m", "pytest", "-q", "-rfE", "-p", "no:cacheprovider"]
        done = subprocess.run(
            [*command, "tests/test_best.py"],
            cwd=copy,
            env={"PYTHONPATH": str(copy / "src"), "PATH": "/usr/bin:/bin", "COLUMNS": "1000"},
            capture_output=True,
            text=True,
            check=False,
        )
    wrong, crashed = [], []
    for test, reason in re.findall(r"^(?:FAILED|ERROR) \S*?::(.*?) - (.*)$", done.stdout, re.M):
        (wrong if WRONG_ANSWER.search(reason) else crashed).append(test)
    return done.returncode, wrong, crashed


def main() -> None:
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda bug: try_bug(bug[2], bug[3]), BUGS))
    code, wrong, crashed = results[0]
    if code != 0 or wrong or crashed:
        sys.exit("The tests fail without any bug, so this check means nothing")
    print("| Bug | What it does | Caught | Tests that saw a wrong answer | Crashes | Example |")
    print("|---|---|---|---:|---:|---|")
    for (name, what, *_), (_, wrong, crashed) in zip(BUGS[1:], results[1:], strict=True):
        example = f"`{wrong[0]}`" if wrong else "none"
        for test in crashed:
            print(f"{name}: crash in {test}", file=sys.stderr)
        caught = "yes" if wrong else "no"
        print(f"| {name} | {what} | {caught} | {len(wrong)} | {len(crashed)} | {example} |")


if __name__ == "__main__":
    main()
