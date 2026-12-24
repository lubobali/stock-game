"""The file with every question and every reply. Lines are only added, never changed.

A question is on the disk before it is sent. Every line has a fingerprint of all lines before it,
and there is a second copy, so a changed or missing line is noticed before we spend money.
The file has prices in it, so it never goes to GitHub.
"""

import fcntl
import json
import os
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path
from threading import RLock

from stock_players.judge import Judged, judge

Key = tuple[str, int, int]


class WrongAnswersError(Exception):
    """The saved answers don't fit. We stop, because asking again would cost money again."""


class InUseError(Exception):
    """Another program uses this file."""


class MoneyLimitError(Exception):
    """The next answer could pass our limit."""


class StoppedError(Exception):
    """Another AI had a problem, so nobody asks anything new."""


@dataclass
class Attempt:
    """One question that we wanted to send. Without a reply we must think that it was paid."""

    about: dict
    highest: Decimal
    judged: Judged = field(init=False)
    ask_again: bool = False
    accepted: bool = False
    seconds: float = 0

    def __post_init__(self) -> None:
        self.judged = Judged("unknown", self.highest, {}, "no reply")

    @property
    def too_expensive(self) -> bool:
        """It cost more than possible. Then our prices are wrong, and a person must look."""
        return self.judged.cost > self.highest and not self.accepted


def money_limit(text: str) -> Decimal:
    try:
        limit = Decimal(text)
    except InvalidOperation:
        raise ValueError("the limit must be a number of dollars") from None
    if not limit.is_finite() or limit <= 0:
        raise ValueError("the limit must be more than 0 dollars")
    return limit


class Store:
    """`made_with` is everything that must stay the same for all answers in one file."""

    def __init__(
        self, file: Path, made_with: dict, limit: Decimal | None = None, new: bool = False
    ) -> None:
        if file.suffix != ".jsonl":
            raise WrongAnswersError("the file name must end with .jsonl, so git ignores it")
        file = file.resolve()  # Another way to write the same path must find the same lock.
        self.files = (file, file.with_name(f"{file.stem}.copy.jsonl"))
        self.limit = limit
        self.lock = RLock()
        self.stopped = False
        self.attempts: list[Attempt] = []
        self.check = ""
        file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.only_one = os.open(file.with_suffix(".lock"), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            self._only_we()
            self._load(made_with, new)
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        if self.only_one >= 0:
            os.close(self.only_one)
            self.only_one = -1

    def _only_we(self) -> None:
        try:
            fcntl.flock(self.only_one, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise InUseError("another program uses the saved answers") from None

    def _load(self, made_with: dict, new: bool) -> None:
        exist = [file.exists() for file in self.files]
        if new:
            if any(exist):
                raise WrongAnswersError("there are saved answers already")
            self._write({"event": "start", "made_with": made_with})
            return
        if not all(exist):
            raise WrongAnswersError("the saved answers or their copy are missing")
        first, second = (file.read_bytes() for file in self.files)
        if first != second:
            raise WrongAnswersError("the saved answers and their copy are different")
        if not first.endswith(b"\n"):
            raise WrongAnswersError("the last line of the saved answers is not complete")
        for number, line in enumerate(first.decode().splitlines(), 1):
            try:
                row = json.loads(line)
                check = row.pop("check")
            except (ValueError, KeyError, TypeError, AttributeError):
                raise WrongAnswersError(f"line {number} is damaged") from None
            if check != self._next_check(row):
                raise WrongAnswersError(f"line {number} was changed, or a line before is missing")
            self.check = check
            if number == 1:
                if row.get("made_with") != made_with:
                    raise WrongAnswersError("these answers were made with another text or data")
            else:
                self._apply(row)

    def _next_check(self, row: dict) -> str:
        return sha256((self.check + json.dumps(row, sort_keys=True)).encode()).hexdigest()

    def _write(self, row: dict) -> None:
        """It returns only when the line is really on the disk, two times."""
        check = self._next_check(row)
        line = (json.dumps(row | {"check": check}, sort_keys=True) + "\n").encode()
        for file in self.files:
            out = os.open(file, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
            try:
                if os.write(out, line) != len(line):
                    raise OSError("the disk is full")
                os.fsync(out)
            finally:
                os.close(out)
        self.check = check

    def _apply(self, row: dict) -> None:
        event = row["event"]
        if event == "asked":
            self.attempts.append(Attempt(row["about"], Decimal(row["highest"])))
            return
        attempt = self.attempts[row["number"]]
        if event == "reply":
            attempt.judged = judge(row["status"], row["text"], attempt.highest)
            attempt.seconds = row["seconds"]
        elif event == "not sent":
            attempt.judged = Judged("free", Decimal(0), {}, "no connection")
        elif event == "ask again":
            attempt.ask_again = True
        elif event == "accepted":
            attempt.accepted = True
        else:
            raise WrongAnswersError(f"unknown line {event!r}")

    def _add(self, row: dict) -> None:
        with self.lock:
            try:
                self._write(row)
            except BaseException:
                self.stopped = True
                raise
            self._apply(row)

    def asked(self, about: dict, highest: Decimal) -> int:
        """Set the money aside and save the question. Only after this may it be sent."""
        with self.lock:
            if self.stopped:
                raise StoppedError("stopped, because something else went wrong")
            if self.limit is None or self.spent() + highest > self.limit:
                raise MoneyLimitError(f"${self.spent():.2f} of ${self.limit or 0:.2f} are used")
            self._add({"event": "asked", "about": about, "highest": str(highest)})
            return len(self.attempts) - 1

    def reply(self, number: int, status: int, text: str, seconds: float) -> Judged:
        row = {"event": "reply", "number": number, "status": status, "text": text}
        self._add(row | {"seconds": seconds})
        return self.attempts[number].judged

    def not_sent(self, number: int) -> None:
        self._add({"event": "not sent", "number": number})

    def ask_again(self, key: Key) -> None:
        """A person decided to ask an unknown question again. The old money stays counted."""
        attempt = self.unknown().get(key)
        if attempt is None:
            raise ValueError("this question isn't open")
        self._add({"event": "ask again", "number": self.attempts.index(attempt)})

    def accept(self, key: Key) -> None:
        """A person looked at the bill of an answer that cost too much."""
        for number, attempt in enumerate(self.attempts):
            if _key(attempt.about) == key and attempt.too_expensive:
                self._add({"event": "accepted", "number": number})
                return
        raise ValueError("this answer didn't cost too much")

    def too_expensive(self) -> list[Key]:
        return [_key(attempt.about) for attempt in self.attempts if attempt.too_expensive]

    def tried(self, key: Key) -> list[Attempt]:
        return [attempt for attempt in self.attempts if _key(attempt.about) == key]

    def unknown(self) -> dict[Key, Attempt]:
        return {
            _key(attempt.about): attempt
            for attempt in self.attempts
            if attempt.judged.kind == "unknown" and not attempt.ask_again
        }

    def answer(self, key: Key) -> Attempt | None:
        found = [a for a in self.attempts if _key(a.about) == key and a.judged.kind == "complete"]
        if len(found) > 1:
            raise WrongAnswersError(f"{key} is saved twice")
        return found[0] if found else None

    def spent(self) -> Decimal:
        """Everything that is paid, and everything that may be paid."""
        with self.lock:
            return sum((attempt.judged.cost for attempt in self.attempts), Decimal(0))


def _key(about: dict) -> Key:
    return about["player"], about["level"], about["day"]
