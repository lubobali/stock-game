"""Rounding is only for display. Half a cent always goes away from zero."""

from fractions import Fraction

import pytest

from stock_engine.rounding import round_half_away


@pytest.mark.parametrize(
    ("exact", "shown"),
    [
        (Fraction(201, 2), 101),
        (Fraction(203, 2), 102),
        (Fraction(-1, 2), -1),
        (Fraction(-201, 2), -101),
        (Fraction(401, 4), 100),
        (Fraction(-401, 4), -100),
        (Fraction(0), 0),
        (Fraction(7), 7),
        (Fraction(201, 2) - Fraction(1, 10**40), 100),
        (Fraction(-1, 2) + Fraction(1, 10**40), 0),
    ],
)
def test_half_goes_away_from_zero(exact: Fraction, shown: int) -> None:
    assert round_half_away(exact) == shown
