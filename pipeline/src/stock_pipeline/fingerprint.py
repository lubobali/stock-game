"""The columns of the tables that the game reads, and the fingerprint of their rows.

It needs nothing else, so the AI players check their data with the same fingerprint.
"""

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

Rows = Sequence[Sequence[Any]]
Tables = Mapping[str, Rows]

# The columns of every table, without the version. The first one is always the level.
COLUMNS = {
    "levels": ("level", "slot", "stock", "name", "first_date", "last_date"),
    "level_prices": ("level", "slot", "day", "date", "cents", "volume"),
    "level_clues": (
        "level",
        "slot",
        "day",
        "trend",
        "low",
        "high",
        "activity",
        "risk",
        "risk_word",
    ),
    "perfect_answers": ("level", "round_id", "limit", "engine", "total"),
    "perfect_orders": ("level", "day", "slot", "side", "shares"),
}
TABLES = tuple(COLUMNS)


def version_of(tables: Tables) -> str:
    """The same rows always give the same name, in any order."""
    content = hashlib.sha256()
    for name in TABLES:
        content.update(f"{name}\n".encode())
        for line in sorted(json.dumps(list(row), default=str) for row in tables[name]):
            content.update(f"{line}\n".encode())
    return content.hexdigest()
