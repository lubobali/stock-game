"""Every answer we paid for, one line each. Lines are only added, never changed.

The file has prices in it, so it never goes to GitHub.
"""

import json
import os
from pathlib import Path
from threading import Lock

Key = tuple[str, int, int]


class WrongAnswersError(Exception):
    """The saved answers don't fit. We stop, because asking again would cost money again."""


class Store:
    def __init__(self, file: Path) -> None:
        self.file = file
        self.lock = Lock()
        self.answers: dict[Key, dict] = {}
        self.costs: list[float] = []
        if file.exists():
            for number, line in enumerate(file.read_text("utf-8").split("\n")[:-1] or [""], 1):
                self._remember(number, line)
            last = file.read_text("utf-8").split("\n")
            if last[-1]:
                self._remember(len(last), last[-1])

    def _remember(self, number: int, line: str) -> None:
        try:
            row = json.loads(line)
            key = (row["player"], row["level"], row["day"])
            cost, body = row["cost"], row["body"]
        except (ValueError, KeyError, TypeError):
            raise WrongAnswersError(f"line {number} of the saved answers is damaged") from None
        self.costs.append(cost)
        if body is None:
            return  # Asked, but no answer came back. It may have cost money.
        if key in self.answers:
            raise WrongAnswersError(f"{key} is saved twice")
        self.answers[key] = row

    def add(self, row: dict) -> None:
        """It returns only when the line is really on the disk."""
        with self.lock:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            with self.file.open("a", encoding="utf-8") as out:
                out.write(json.dumps(row) + "\n")
                out.flush()
                os.fsync(out.fileno())
            self.costs.append(row["cost"])
            if row["body"] is not None:
                self.answers[row["player"], row["level"], row["day"]] = row

    def spent(self) -> float:
        return sum(self.costs)
