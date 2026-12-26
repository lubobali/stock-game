"""Every question to the AI is written down before it is asked, and its answer right after.

So two windows or many clicks never ask twice for the same thing, and nothing gets lost.
"""

from collections.abc import Sequence
from typing import Literal

import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from stock_app.position import Position

Kind = Literal["example", "coach"]

TABLE = """
-- What the AI wrote for a day of a level. `problem` says why the page did not show it.
CREATE TABLE IF NOT EXISTS game.ai_texts (
    player text NOT NULL,
    game integer NOT NULL,
    level integer NOT NULL,
    day integer NOT NULL CHECK (day BETWEEN 1 AND 30),
    kind text NOT NULL CHECK (kind IN ('example', 'coach')),
    asked_at timestamptz NOT NULL DEFAULT now(),
    answered_at timestamptz,
    answer text,
    problem text,
    -- The tools that the coach used, in order
    steps jsonb NOT NULL DEFAULT '[]',
    seconds real,
    PRIMARY KEY (player, game, level, day, kind),
    FOREIGN KEY (player, game, level) REFERENCES game.level_starts
);
"""
CLAIM = """
INSERT INTO game.ai_texts (player, game, level, day, kind) VALUES (%s, %s, %s, %s, %s)
ON CONFLICT DO NOTHING
"""
SAVE = """
UPDATE game.ai_texts
SET answered_at = now(), answer = %s, problem = %s, steps = %s, seconds = %s
WHERE player = %s AND game = %s AND level = %s AND day = %s AND kind = %s
"""
SAVED = """
SELECT answer, steps FROM game.ai_texts
WHERE player = %s AND game = %s AND level = %s AND day = %s AND kind = %s
    AND answered_at IS NOT NULL AND problem IS NULL
"""


class Page:
    """The place of one text: a player, a day of a level, and what it is about."""

    def __init__(
        self, pool: ConnectionPool, player: str, now: Position, day: int, kind: Kind
    ) -> None:
        self._pool = pool
        self._where = [player, now.game, now.level, day, kind]

    def claim(self) -> bool:
        """True only for the first one who asks."""
        with self._pool.connection() as connection:
            return connection.execute(CLAIM, self._where).rowcount == 1

    def save(
        self,
        answer: str | None,
        problem: str | None,
        seconds: float,
        steps: Sequence[str] = (),
    ) -> None:
        with self._pool.connection() as connection:
            connection.execute(SAVE, [answer, problem, Jsonb(list(steps)), seconds, *self._where])

    def saved(self) -> tuple[str, list[str]] | None:
        """The text and the steps, if it is there and passed the check."""
        with self._pool.connection() as connection:
            row: psycopg.rows.TupleRow | None = connection.execute(SAVED, self._where).fetchone()
        return (row[0], row[1]) if row else None
