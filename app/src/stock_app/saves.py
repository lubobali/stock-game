"""The tables with the saved games. Only orders and results are saved, never a portfolio."""

from collections.abc import Sequence
from typing import NamedTuple

import psycopg
from psycopg.types.json import Jsonb
from stock_engine.play import Order

from stock_app.market import AIS, DAYS, Versions
from stock_app.rules import Ended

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
-- `level` says which prices, `step` is the number on the screen. In the first game they are equal.
-- It may be empty, so the version before this one could still start a level. This fills it.
ALTER TABLE game.level_starts ADD COLUMN IF NOT EXISTS step integer;
UPDATE game.level_starts SET step = level WHERE step IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS one_level_per_step ON game.level_starts (player, game, step);
"""

# One question, so a click in another tab can't change half of the answer.
LEVELS = """
SELECT start.game, start.step, start.level, start.prices, start.ai, result.total, (
    SELECT coalesce(jsonb_agg(day.orders ORDER BY day.day), '[]') FROM game.days AS day
    WHERE (day.player, day.game, day.level) = (start.player, start.game, start.level)
), EXISTS (
    SELECT FROM game.level_starts AS old
    WHERE (old.player, old.level) = (start.player, start.level) AND old.game < start.game
)
FROM game.level_starts AS start
LEFT JOIN game.level_results AS result USING (player, game, level)
WHERE start.player = %s
"""
LAST_LEVEL = LEVELS + "ORDER BY start.game DESC, start.step DESC LIMIT 1"
LEVELS_OF_GAME = LEVELS + "AND start.game = %s ORDER BY start.step"
# After the last saved day comes one more: the day of the stop, or day 30.
ENDED = """
SELECT result.game, result.total, played.days, (
    SELECT count(*) FROM market.ai_days AS bot
    WHERE (bot.version, bot.level, bot.day) = (start.ai, start.level, played.days + 1)
        AND bot.player = ANY(%s) AND bot.total < result.total
)
FROM game.level_results AS result
JOIN game.level_starts AS start USING (player, game, level)
CROSS JOIN LATERAL (
    SELECT count(*) AS days FROM game.days AS day
    WHERE (day.player, day.game, day.level) = (start.player, start.game, start.level)
) AS played
WHERE result.player = %s
"""
ENDED_IN_GAME = ENDED + "AND start.game = %s AND start.step <= %s ORDER BY start.step"
ALL_ENDED = ENDED + "ORDER BY start.game, start.step"
# A level this player never saw, or the one from longest ago. Never the same twice in one game.
NEW_LEVEL = """
SELECT number.level, count(start.game) > 0 FROM generate_series(1, %s) AS number (level)
LEFT JOIN game.level_starts AS start ON start.level = number.level AND start.player = %s
GROUP BY number.level HAVING coalesce(bool_and(start.game <> %s), true)
ORDER BY max(start.started_at) NULLS FIRST, number.level LIMIT 1
"""
SAVE_DAYS = """
INSERT INTO game.days (player, game, level, day, orders)
SELECT %s, %s, %s, %s + move.number, move.orders
FROM unnest(%s::jsonb[]) WITH ORDINALITY AS move (orders, number)
"""


class SavedLevel(NamedTuple):
    """`practice`: the player has seen these prices in an older game."""

    game: int
    step: int
    level: int
    versions: Versions
    total: int | None
    moves: list[list[Order]]
    practice: bool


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
        level = connection.execute(LAST_LEVEL, [player])
    row = level.fetchone()
    return _level(row) if row else None


def last_level(connection: psycopg.Connection, player: str) -> SavedLevel | None:
    row = connection.execute(LAST_LEVEL, [player]).fetchone()
    return _level(row) if row else None


def levels_of(connection: psycopg.Connection, player: str, game: int) -> list[SavedLevel]:
    return [_level(row) for row in connection.execute(LEVELS_OF_GAME, [player, game])]


def ended_levels(connection: psycopg.Connection, player: str, game: int, last: int) -> list[Ended]:
    """All levels up to step `last`. They are over, so no click in another window changes them."""
    rows = connection.execute(ENDED_IN_GAME, [list(AIS), player, game, last])
    return [_ended(*row) for _, *row in rows]


def all_ended(connection: psycopg.Connection, player: str) -> dict[int, list[Ended]]:
    """The finished levels of every game."""
    games: dict[int, list[Ended]] = {}
    for game, *row in connection.execute(ALL_ENDED, [list(AIS), player]):
        games.setdefault(game, []).append(_ended(*row))
    return games


def _ended(total: int, days: int, beaten: int) -> Ended:
    return Ended(total, beaten, days < DAYS - 1)


def new_level(
    connection: psycopg.Connection, player: str, game: int, levels: int
) -> tuple[int, bool]:
    """Which prices come next in this game, and has the player seen them before?"""
    [new] = connection.execute(NEW_LEVEL, [levels, player, game]).fetchall()
    return new


def _level(row: tuple) -> SavedLevel:
    game, step, level, prices, ai, total, days, practice = row
    moves = [[Order(*order) for order in orders] for orders in days]
    return SavedLevel(game, step, level, Versions(prices, ai), total, moves, practice)


def save_start(connection: psycopg.Connection, player: str, new: SavedLevel, engine: str) -> None:
    connection.execute(
        "INSERT INTO game.level_starts (player, game, step, level, prices, ai, engine)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s)",
        [player, new.game, new.step, new.level, *new.versions, engine],
    )


def save_days(
    connection: psycopg.Connection,
    where: tuple[str, int, int],
    first_day: int,
    moves: Sequence[Sequence[Order]],
) -> None:
    """One question for all days, so a skip of 5 days is one trip."""
    orders = [Jsonb([[o.stock, o.side, o.shares] for o in day]) for day in moves]
    connection.execute(SAVE_DAYS, [*where, first_day - 1, orders])


def save_result(connection: psycopg.Connection, where: tuple[str, int, int], total: int) -> None:
    """`where` is the player, the game and the level."""
    connection.execute(
        "INSERT INTO game.level_results (player, game, level, total) VALUES (%s, %s, %s, %s)",
        [*where, total],
    )
