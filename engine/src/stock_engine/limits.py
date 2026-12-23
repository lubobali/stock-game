"""The sizes that the engine supports. All money is in whole cents."""

from typing import TypeGuard

from stock_engine.errors import BadRoundError

MAX_STOCKS = 50
MIN_DAYS = 2
MAX_DAYS = 250
MAX_PRICE = 1_000_000
# The highest "too big" limit that is tested. Raise it only together with the tests.
MAX_LIMIT = 20_000_000
DEFAULT_LIMIT = 10_000_000


def is_whole(value: object) -> TypeGuard[int]:
    """True only for real integers. Python counts True and False as integers, so we don't."""
    return isinstance(value, int) and not isinstance(value, bool)


def short(value: object) -> str:
    """The value for a message, cut if it is long. Python can't print giant numbers at all."""
    try:
        text = repr(value)
    except ValueError:
        return "a giant number"
    return text if len(text) <= 40 else text[:40] + "..."


def check_whole(value: object, name: str, low: int, high: int | None = None) -> None:
    """Refuse anything that isn't a whole number from low to high."""
    if not is_whole(value) or value < low or (high is not None and value > high):
        allowed = f"at least {low}" if high is None else f"from {low} to {high}"
        raise BadRoundError(f"{name} must be a whole number {allowed}, got {short(value)}")
