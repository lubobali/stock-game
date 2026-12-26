"""Old examples: one stock on one day of the past, and what happened in the 10 days after.

Here is what "similar" means. A job makes the examples (jobs/build_library.py), and the game
searches them by the seven numbers of the Joker.
"""

from stock_app.facts import Facts

# Trading days that an example shows, before its day and after it.
BEFORE = AFTER = 10
# A normal step of each number. Divided by it, all seven count the same.
SIZES = Facts(today=15, week=30, month=60, year=200, calm=7, high=100, busy=4)
# Two examples by chance are usually 3.8 apart. Farther than this is not similar.
CLOSE = 1.5


def vector(facts: Facts) -> str:
    """The seven numbers as the database wants them."""
    return "[" + ",".join(str(n / size) for n, size in zip(facts, SIZES, strict=True)) + "]"


def direction(name: str, number: int) -> str:
    """For example "week fell". A number of 0 has its own word, so it fits only another 0."""
    return f"{name} {'fell' if number < 0 else 'rose' if number > 0 else 'same'}"
