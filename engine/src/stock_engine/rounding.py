"""Rounding for display. The engine itself always keeps exact numbers."""

from fractions import Fraction


def round_half_away(exact: Fraction) -> int:
    """Round to a whole number, with halves going away from zero.

    >>> round_half_away(Fraction(201, 2))
    101
    """
    size = (2 * abs(exact.numerator) + exact.denominator) // (2 * exact.denominator)
    return size if exact >= 0 else -size
