"""Reads the approved prices from the market tables. The app may not change them."""

from typing import NamedTuple

import psycopg
from stock_engine.game_round import GameRound

SLOTS = ("A", "B", "C", "D", "E")
DAYS = 30
START_CASH = 1_000_000
AIS = ("ChatGPT", "Claude", "Grok", "DeepSeek")


class Versions(NamedTuple):
    """The prices and the AI results of a level. A started level keeps them until its end."""

    prices: str
    ai: str


class Open(NamedTuple):
    """`stocks`: how many different ones are in these levels. `answers` and
    `bot_games`: of the four bots. A game is one bot in one level, all 30 days."""

    versions: Versions
    levels: int
    stocks: int
    answers: int
    bot_games: int


# One question, so the two versions always fit together. `ai_shown` is empty if they don't.
# Without the long history of the prices, no new level can be started.
LIVE = """
SELECT prices.version, ai.version,
    (SELECT count(DISTINCT level) FROM market.ai_results AS r WHERE r.version = ai.version),
    (SELECT count(DISTINCT stock) FROM market.levels AS l WHERE l.version = prices.version
        AND level IN (SELECT level FROM market.ai_results AS r WHERE r.version = ai.version)),
    (SELECT count(*) FROM market.ai_days AS d
        WHERE d.version = ai.version AND d.player = ANY(%s) AND d.day < %s),
    (SELECT count(*) FROM market.ai_days AS d
        WHERE d.version = ai.version AND d.player = ANY(%s) AND d.day = %s)
FROM market.live AS prices CROSS JOIN market.ai_shown AS ai
JOIN market.history_of AS link ON link.prices = prices.version
WHERE prices.version IS NOT NULL
"""

PRICES = """
SELECT day, slot, cents FROM market.level_prices
WHERE version = %s AND level = %s AND day BETWEEN 1 AND %s
"""


def open_levels(connection: psycopg.Connection) -> Open | None:
    """What can be started now: from level 1 up to `levels`. None if nothing is open.

    The jobs make the tables, so before their first run there are none.
    """
    try:
        # Its own small transaction: a missing table must not break the one of a click.
        with connection.transaction():
            row = connection.execute(LIVE, [list(AIS), DAYS] * 2).fetchone()
    except psycopg.errors.UndefinedTable:
        return None
    return Open(Versions(*row[:2]), *row[2:]) if row else None


def read_round(connection: psycopg.Connection, version: str, level: int) -> GameRound:
    """All 30 days of a level, also the future ones. They must never leave the server."""
    found = {
        (day, slot): cents
        for day, slot, cents in connection.execute(PRICES, [version, level, DAYS])
    }
    if len(found) != DAYS * len(SLOTS):
        raise LookupError(f"level {level} doesn't have all prices")
    rows = tuple(tuple(found[day, slot] for slot in SLOTS) for day in range(1, DAYS + 1))
    return GameRound(SLOTS, rows, START_CASH)
