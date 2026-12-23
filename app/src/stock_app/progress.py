"""Remembers in the database which days a player has finished."""

from psycopg_pool import ConnectionPool

LAST_DAY = 30

# This small test app has only one game with one level.
GAME = 1
LEVEL = 1

CREATE_TABLE = """
CREATE SCHEMA IF NOT EXISTS game;
CREATE TABLE IF NOT EXISTS game.finished_days (
    player text NOT NULL CHECK (player <> ''),
    game integer NOT NULL CHECK (game >= 1),
    level integer NOT NULL CHECK (level BETWEEN 1 AND 100),
    day integer NOT NULL CHECK (day BETWEEN 1 AND 29),
    finished_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (player, game, level, day)
);
"""

CURRENT_DAY = """
SELECT coalesce(max(day), 0) + 1 FROM game.finished_days
WHERE player = %(player)s AND game = %(game)s AND level = %(level)s
"""

# Saves the day only if it is the current one. If two clicks arrive together, the key of the
# table lets only one of them in.
FINISH_DAY = f"""
INSERT INTO game.finished_days (player, game, level, day)
SELECT %(player)s, %(game)s, %(level)s, %(day)s
WHERE %(day)s = ({CURRENT_DAY})
ON CONFLICT DO NOTHING
"""


class Progress:
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def create_table(self) -> None:
        with self._pool.connection() as connection:
            connection.execute(CREATE_TABLE)

    def day(self, player: str) -> int:
        """The day the player is on now, from 1 to 30."""
        with self._pool.connection() as connection:
            row = connection.execute(
                CURRENT_DAY, {"player": player, "game": GAME, "level": LEVEL}
            ).fetchone()
        assert row is not None
        return row[0]

    def finish_day(self, player: str, day: int) -> bool:
        """Finish `day` and go to the next one. False if it isn't the player's current day."""
        if not 1 <= day < LAST_DAY:
            return False
        with self._pool.connection() as connection:
            saved = connection.execute(
                FINISH_DAY, {"player": player, "game": GAME, "level": LEVEL, "day": day}
            )
            return saved.rowcount == 1
