"""Which set of stocks comes next: by chance, but no chart shows the days of a later set."""

from collections.abc import Callable

import psycopg

# The levels that are not in this game yet, and if the player has seen them in an older one. The
# list has the newer levels with a company of this one: their charts show its days.
FREE_LEVELS = """
SELECT number.level, count(start.game) > 0, ARRAY(
    SELECT DISTINCT newer.level FROM market.levels AS old
    JOIN market.levels AS newer USING (version, stock)
    WHERE old.version = %(prices)s AND old.level = number.level AND newer.level <= %(levels)s
        AND newer.last_date > old.last_date
) FROM generate_series(1, %(levels)s) AS number (level)
LEFT JOIN game.level_starts AS start ON start.level = number.level AND start.player = %(player)s
GROUP BY number.level HAVING coalesce(bool_and(start.game <> %(game)s), true)
ORDER BY number.level
"""


def new_level(
    connection: psycopg.Connection,
    player: str,
    game: int,
    levels: int,
    prices: str,
    pick: Callable[[int], int],
) -> tuple[int, bool] | None:
    """Which prices come next in this game, and has the player seen them before?

    By chance, first from the ones that this player never saw. Never the same twice in one game.
    A level with an old chart comes before a newer one with the same company. If the newer one was
    already played, the old one has no secrets left, so it comes last.
    None: this game has already used every set.
    """
    where = {"prices": prices, "levels": levels, "player": player, "game": game}
    free = connection.execute(FREE_LEVELS, where).fetchall()
    found = [one for one in free if not one[1]] or free
    left = {level for level, *_ in found}
    found = [one for one in found if left.issuperset(one[2])] or found
    too_new = {level for *_, newer in found for level in newer}
    found = [one for one in found if one[0] not in too_new]
    return found[pick(len(found))][:2] if found else None
