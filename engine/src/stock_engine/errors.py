"""Errors that mean our own data or code is wrong, never that a player made a bad move."""


class BadRoundError(ValueError):
    """The round can't be played or scored with this data."""
