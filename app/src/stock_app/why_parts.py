"""What an explanation is made of, and how the numbers come into it.

Every number has a key: A for the right stock, B for the player's. Our own sentences have only the
keys, and so does the text of the AI. This code writes the real numbers in, so nobody can invent
one.
"""

import re
from collections.abc import Sequence
from typing import NamedTuple

KEY = re.compile(r"\{(\w+)\}")


class Number(NamedTuple):
    """`says` is what it means. `way`: 1 up, -1 down, 0 neither. `must`: the reason needs it."""

    key: str
    value: str
    says: str
    way: int = 0
    must: bool = False


class WhyWrong(NamedTuple):
    """`because` is the reason without numbers, and `own` our whole text with the keys."""

    question: str
    right: str
    given: str
    numbers: list[Number]
    because: list[str]
    own: str
    tip: str

    @property
    def text(self) -> str:
        return fill(self.own, self.numbers)


def fill(text: str, numbers: Sequence[Number]) -> str:
    """Writes the real numbers in. An unknown key is a KeyError."""
    values = {one.key: one.value for one in numbers}
    return KEY.sub(lambda match: values[match[1]], text)
