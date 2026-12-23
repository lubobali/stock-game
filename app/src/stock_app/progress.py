"""Remembers which day the player is on. For now only in memory: a restart begins at day 1."""

from threading import Lock

LAST_DAY = 30


class WrongDay(Exception):
    """The click was for a day that isn't the player's current day, or the 30 days are over."""


class Progress:
    def __init__(self) -> None:
        self._day = 1
        self._lock = Lock()

    @property
    def day(self) -> int:
        return self._day

    def next_day(self, day: int) -> int:
        """Move on from `day`. The same click can never count twice."""
        with self._lock:
            if day != self._day or day == LAST_DAY:
                raise WrongDay
            self._day += 1
            return self._day
