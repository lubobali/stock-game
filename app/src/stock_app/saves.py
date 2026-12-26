"""The tables with the saved games. Only orders and results are saved, never a portfolio."""

from collections.abc import Sequence
from typing import NamedTuple

import psycopg
from psycopg.types.json import Jsonb
from stock_engine.play import Order

from stock_app.market import Versions

# Starting over is not possible yet, so everybody plays game number 1.
GAME = 1

CREATE_TABLES = """
CREATE SCHEMA IF NOT EXISTS game;
CREATE TABLE IF NOT EXISTS game.players (
    player text PRIMARY KEY CHECK (player <> ''),
    joined_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS game.level_starts (
    player text NOT NULL REFERENCES game.players,
    game integer NOT NULL CHECK (game >= 1),
    level integer NOT NULL CHECK (level BETWEEN 1 AND 100),
    prices text NOT NULL,
    ai text NOT NULL,
    engine text NOT NULL,
    started_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (player, game, level)
);
CREATE TABLE IF NOT EXISTS game.days (
    player text NOT NULL,
    game integer NOT NULL,
    level integer NOT NULL,
    day integer NOT NULL CHECK (day BETWEEN 1 AND 29),
    -- [["A", "buy", 10], ...]. An empty list is a wait.
    orders jsonb NOT NULL CHECK (jsonb_typeof(orders) = 'array'),
    saved_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (player, game, level, day),
    FOREIGN KEY (player, game, level) REFERENCES game.level_starts
);
CREATE TABLE IF NOT EXISTS game.level_results (
    player text NOT NULL,
    game integer NOT NULL,
    level integer NOT NULL,
    total bigint NOT NULL,
    finished_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (player, game, level),
    FOREIGN KEY (player, game, level) REFERENCES game.level_starts
);
"""

# One question, so a click in another tab can't change half of the answer.
LEVELS = """
SELECT start.level, start.prices, start.ai, result.total, (
    SELECT coalesce(jsonb_agg(day.orders ORDER BY day.day), '[]') FROM game.days AS day
    WHERE (day.player, day.game, day.level) = (start.player, start.game, start.level)
)
FROM game.level_starts AS start
LEFT JOIN game.level_results AS result USING (player, game, level)
WHERE start.player = %s AND start.game = %s
"""
LAST_LEVEL = LEVELS + "ORDER BY start.level DESC LIMIT 1"
ALL_LEVELS = LEVELS + "ORDER BY start.level"
TOTALS_BEFORE = """
SELECT total FROM game.level_results WHERE player = %s AND game = %s AND level < %s
"""
SAVE_DAYS = """
INSERT INTO game.days (player, game, level, day, orders)
SELECT %s, %s, %s, %s + move.number, move.orders
FROM unnest(%s::jsonb[]) WITH ORDINALITY AS move (orders, number)
"""


class SavedLevel(NamedTuple):
    level: int
    versions: Versions
    total: int | None
    moves: list[list[Order]]


def add_player(connection: psycopg.Connection, player: str) -> None:
    connection.execute(
        "INSERT INTO game.players (player) VALUES (%s) ON CONFLICT DO NOTHING", [player]
    )


def lock_and_read(connection: psycopg.Connection, player: str) -> SavedLevel | None:
    """The last level. Other clicks of this player wait here until our transaction ends.

    Both questions travel together. The database reads the level only after the lock is ours.
    """
    with connection.pipeline():
        connection.execute("SELECT FROM game.players WHERE player = %s FOR UPDATE", [player])
        level = connection.execute(LAST_LEVEL, [player, GAME])
    row = level.fetchone()
    return _level(row) if row else None


def last_level(connection: psycopg.Connection, player: str) -> SavedLevel | None:
    row = connection.execute(LAST_LEVEL, [player, GAME]).fetchone()
    return _level(row) if row else None


def all_levels(connection: psycopg.Connection, player: str) -> list[SavedLevel]:
    return [_level(row) for row in connection.execute(ALL_LEVELS, [player, GAME])]


def totals_before(connection: psycopg.Connection, player: str, level: int) -> list[int]:
    """These levels are finished, so no click in another window can change them."""
    return [total for (total,) in connection.execute(TOTALS_BEFORE, [player, GAME, level])]


def _level(row: tuple) -> SavedLevel:
    level, prices, ai, total, days = row
    moves = [[Order(*order) for order in orders] for orders in days]
    return SavedLevel(level, Versions(prices, ai), total, moves)


def save_start(
    connection: psycopg.Connection, player: str, level: int, versions: Versions, engine: str
) -> None:
    connection.execute(
        "INSERT INTO game.level_starts (player, game, level, prices, ai, engine)"
        " VALUES (%s, %s, %s, %s, %s, %s)",
        [player, GAME, level, *versions, engine],
    )


def save_days(
    connection: psycopg.Connection,
    player: str,
    level: int,
    first_day: int,
    moves: Sequence[Sequence[Order]],
) -> None:
    """One question for all days, so a skip of 5 days is one trip."""
    orders = [Jsonb([[o.stock, o.side, o.shares] for o in day]) for day in moves]
    connection.execute(SAVE_DAYS, [player, GAME, level, first_day - 1, orders])


def save_result(connection: psycopg.Connection, player: str, level: int, total: int) -> None:
    connection.execute(
        "INSERT INTO game.level_results (player, game, level, total) VALUES (%s, %s, %s, %s)",
        [player, GAME, level, total],
    )
