"""What an explanation is made of, and how the numbers come into it.

Every fact has a key: A for the right stock, B for the player's. A key stands for a whole piece of a
sentence, like "fell 8.0% in the last month", so the verb, the number and the time always belong
together. Our own sentences have only the keys, and so does the text of the AI. This code writes
the real pieces in, so nobody can invent one.
"""

import re
from collections.abc import Sequence
from typing import NamedTuple

KEY = re.compile(r"\{(\w+)\}")


class Fact(NamedTuple):
    """What one stock did. `form` has a hole for each value. `must`: the reason needs it."""

    key: str
    form: str
    values: tuple[str, ...] = ()
    must: bool = False

    @property
    def text(self) -> str:
        return self.form.format(*self.values)

    @property
    def without_numbers(self) -> str:
        return self.form.format(*("#" for _ in self.values))


class WhyWrong(NamedTuple):
    """`because` is the reason without numbers, and `own` our whole text with the keys.

    `others` are companies that may be named too.
    """

    question: str
    right: str
    given: str
    facts: list[Fact]
    because: list[str]
    own: str
    tip: str
    others: tuple[str, ...] = ()

    @property
    def text(self) -> str:
        return fill(self.own, self.facts)


def fill(text: str, facts: Sequence[Fact]) -> str:
    """Writes the real pieces in. An unknown key is a KeyError."""
    pieces = {one.key: one.text for one in facts}
    return KEY.sub(lambda match: pieces[match[1]], text)
