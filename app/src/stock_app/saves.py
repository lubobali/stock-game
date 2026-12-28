"""Reads and writes the saved games. Only orders and results are saved, never a portfolio."""

from collections.abc import Callable, Sequence
from typing import NamedTuple

import psycopg
from psycopg.types.json import Jsonb
from stock_engine.play import Order

from stock_app.cards import load
from stock_app.market import AIS, Versions
from stock_app.question import Asked, Clue, Question
from stock_app.rules import HEARTS, Ended, Why

# One question, so a click in another tab can't change half of the answer.
LEVELS = """
SELECT start.game, start.step, start.level, start.prices, start.ai, start.rules, start.rows,
    CASE WHEN start.rules = 1 THEN start.step ELSE 1 + (
        SELECT count(*) FROM game.level_starts AS old
        JOIN game.level_results AS passed USING (player, game, level)
        WHERE (old.player, old.game) = (start.player, start.game)
            AND old.step < start.step AND passed.passed
    ) END, result.total, (
    SELECT coalesce(jsonb_agg(day.orders ORDER BY day.day), '[]') FROM game.days AS day
    WHERE (day.player, day.game, day.level) = (start.player, start.game, start.level)
), (
    SELECT coalesce(jsonb_agg(
        jsonb_build_array(asked.day, asked.kind, asked.clues, asked.answer, asked.given,
            asked.card)
        ORDER BY asked.day
    ), '[]') FROM game.questions AS asked
    WHERE (asked.player, asked.game, asked.level) = (start.player, start.game, start.level)
), EXISTS (
    SELECT FROM game.level_starts AS old
    WHERE (old.player, old.level) = (start.player, start.level) AND old.game < start.game
), (
    SELECT count(*) FROM game.level_starts AS old
    JOIN game.questions AS asked USING (player, game, level)
    WHERE (old.player, old.game) = (start.player, start.game)
        AND old.step < start.step AND asked.given <> asked.answer
) + (
    SELECT count(*) FROM game.level_starts AS old
    JOIN game.level_results AS lost USING (player, game, level)
    WHERE (old.player, old.game) = (start.player, start.game)
        AND old.step < start.step AND lost.why IN ('danger', 'bots')
)
FROM game.level_starts AS start
LEFT JOIN game.level_results AS result USING (player, game, level)
WHERE start.player = %s
"""
LAST_LEVEL = LEVELS + "ORDER BY start.game DESC, start.step DESC LIMIT 1"
LEVELS_OF_GAME = LEVELS + "AND start.game = %s ORDER BY start.step"
# After the last saved day comes one more: the day of the stop, or day 30.
ENDED = """
SELECT result.game, result.total, result.passed, result.why, (
    SELECT count(*) FROM market.ai_days AS bot
    WHERE (bot.version, bot.level, bot.day) = (start.ai, start.level, played.days + 1)
        AND bot.player = ANY(%s) AND bot.total < result.total
), (
    SELECT count(*) FROM game.questions AS asked
    WHERE (asked.player, asked.game, asked.level) = (start.player, start.game, start.level)
        AND asked.given <> asked.answer
) + CASE WHEN result.why IN ('danger', 'bots') THEN 1 ELSE 0 END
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
BEATEN = """
SELECT count(*) FROM market.ai_days
WHERE version = %s AND level = %s AND day = %s AND player = ANY(%s) AND total < %s
"""
# The levels that are not in this game yet, and if the player has seen them in an older one.
FREE_LEVELS = """
SELECT number.level, count(start.game) > 0 FROM generate_series(1, %s) AS number (level)
LEFT JOIN game.level_starts AS start ON start.level = number.level AND start.player = %s
GROUP BY number.level HAVING coalesce(bool_and(start.game <> %s), true)
ORDER BY number.level
"""
SAVE_DAYS = """
INSERT INTO game.days (player, game, level, day, orders)
SELECT %s, %s, %s, %s + move.number, move.orders
FROM unnest(%s::jsonb[]) WITH ORDINALITY AS move (orders, number)
"""


class SavedLevel(NamedTuple):
    """`practice`: the player has seen these prices in an older game.

    `rows` is the order of the stocks on the page. `stage` is the level on the page, and `step` the
    number of the try: after a lost level comes the same stage again. `hearts` were
    left at its start.
    """

    game: int
    step: int
    level: int
    versions: Versions
    rules: int
    rows: tuple[str, ...]
    stage: int
    total: int | None
    moves: list[list[Order]]
    asked: tuple[Asked, ...]
    practice: bool
    hearts: int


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


def _ended(total: int, passed: bool | None, why: Why | None, beaten: int, lost: int) -> Ended:
    return Ended(total, beaten, passed, why, lost)


def beaten_bots(connection: psycopg.Connection, ai: str, level: int, day: int, total: int) -> int:
    """How many bots had less money on this day? The same money does not count."""
    [(count,)] = connection.execute(BEATEN, [ai, level, day, list(AIS), total]).fetchall()
    return count


def new_level(
    connection: psycopg.Connection,
    player: str,
    game: int,
    levels: int,
    pick: Callable[[int], int],
) -> tuple[int, bool] | None:
    """Which prices come next in this game, and has the player seen them before?

    By chance, first from the ones that this player never saw. Never the same twice in one game.
    None: this game has already used every set.
    """
    free = connection.execute(FREE_LEVELS, [levels, player, game]).fetchall()
    found = [one for one in free if not one[1]] or free
    return found[pick(len(found))] if found else None


def _level(row: tuple) -> SavedLevel:
    game, step, level, prices, ai, rules, rows, stage, total, days, questions, practice, lost = row
    moves = [[Order(*order) for order in orders] for orders in days]
    asked = tuple(
        Asked(day, _question(kind, clues, answer, card), given)
        for day, kind, clues, answer, given, card in questions
    )
    versions = Versions(prices, ai)
    return SavedLevel(
        *(game, step, level, versions, rules, tuple(rows), stage),
        *(total, moves, asked, practice, HEARTS - lost),
    )


def _question(kind: str, clues: list[list[str]], answer: str, card: dict | None) -> Question:
    whole = load(kind, answer, card) if card else None
    return Question(kind, tuple(Clue(*clue) for clue in clues), answer, whole)


def save_start(connection: psycopg.Connection, player: str, new: SavedLevel, engine: str) -> None:
    connection.execute(
        "INSERT INTO game.level_starts"
        " (player, game, step, level, prices, ai, engine, rules, rows)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        [
            player,
            new.game,
            new.step,
            new.level,
            *new.versions,
            engine,
            new.rules,
            "".join(new.rows),
        ],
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


def save_result(
    connection: psycopg.Connection, where: tuple[str, int, int], total: int, why: Why | None
) -> None:
    """`where` is the player, the game and the level. Without a `why` the level is passed."""
    connection.execute(
        "INSERT INTO game.level_results (player, game, level, total, passed, why)"
        " VALUES (%s, %s, %s, %s, %s, %s)",
        [*where, total, why is None, why],
    )
