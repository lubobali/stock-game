"""The 4 clues of one stock on one day, with exact fractions. This is the answer key.

It gets only the prices and volumes up to that day, so it can't know the future. All percentages
and ratios are saved in hundredths, with halves going away from zero.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise

from stock_engine.rounding import round_half_away

DAYS_NEEDED = 252


@dataclass(frozen=True)
class Clues:
    trend: int
    """Change from 5 trading days ago, in hundredths of a percent."""
    low: int
    high: int
    """Lowest and highest closing price of 252 trading days with today, in cents."""
    activity: int | None
    """Today's volume compared with the 30 days before, in hundredths. 200 means 2x."""
    risk: int
    """Average daily change without the minus signs, in hundredths of a percent."""
    risk_word: str


def risk_word(percent: Fraction) -> str:
    if percent < 1:
        return "low"
    return "medium" if percent <= Fraction(5, 2) else "high"


def clues_on(cents: Sequence[int], volume: Sequence[int]) -> Clues:
    """The last price and volume are today's."""
    if len(cents) < DAYS_NEEDED or len(volume) != len(cents):
        raise ValueError(f"the clues need {DAYS_NEEDED} days of prices and volumes")
    today = cents[-1]
    year = cents[-DAYS_NEEDED:]
    before = sum(volume[-31:-1])
    last_31 = cents[-31:]
    changes = [Fraction(100 * abs(new - old), old) for old, new in pairwise(last_31)]
    risk = sum(changes, Fraction(0)) / len(changes)
    return Clues(
        trend=round_half_away(Fraction(10_000 * (today - cents[-6]), cents[-6])),
        low=min(year),
        high=max(year),
        activity=round_half_away(Fraction(100 * 30 * volume[-1], before)) if before else None,
        risk=round_half_away(100 * risk),
        risk_word=risk_word(risk),
    )
