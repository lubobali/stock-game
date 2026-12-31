"""A chart shows the whole past. So a newer set of a company never comes before an older one."""

from collections import Counter
from datetime import date
from itertools import pairwise
from random import Random

import psycopg
import pytest
from made_up_market import add_ai_results, add_prices
from psycopg_pool import ConnectionPool

from stock_app.draw import new_level

SETS = 7
# The newer set, and the older one with the same company: 2 is older than 1, and so on.
SHARED = [(1, 2), (2, 5), (4, 3), (7, 5)]
YEARS = {5: 2012, 2: 2014, 1: 2016, 3: 2018, 4: 2019, 7: 2021, 6: 2023}


@pytest.fixture
def shared(market: psycopg.Connection) -> psycopg.Connection:
    """Seven sets, each in its own year. Four companies come twice."""
    add_prices(market, "prices-7", levels=SETS)
    add_ai_results(market, "ai-7", levels=SETS)
    for level, year in YEARS.items():
        dates = [date(year, 3, 1), date(year, 4, 11), level]
        market.execute(
            "UPDATE market.levels SET first_date = %s, last_date = %s"
            " WHERE version = 'prices-7' AND level = %s",
            dates,
        )
    for number, (newer, older) in enumerate(SHARED):
        market.execute(
            "UPDATE market.levels SET stock = %s"
            " WHERE version = 'prices-7' AND level IN (%s, %s) AND slot = %s",
            [f"TWICE{number}", newer, older, "ABCDE"[number]],
        )
    return market


def draw(connection: psycopg.Connection, dice: Random, seen: list[int], player: str) -> list[int]:
    """All sets of a game, one after the other. `seen` were played before."""
    sets = []
    connection.execute("INSERT INTO game.players (player) VALUES (%s)", [player])
    while len(sets) < SETS:
        if len(sets) < len(seen):
            level = seen[len(sets)]
        else:
            found = new_level(connection, player, 1, SETS, "prices-7", dice.randrange)
            assert found is not None
            level = found[0]
        sets.append(level)
        connection.execute(
            "INSERT INTO game.level_starts"
            " (player, game, step, level, prices, ai, engine, rules, rows)"
            " VALUES (%s, 1, %s, %s, 'prices-7', 'ai-7', '1.0.0', 4, 'ABCDE')",
            [player, len(sets), level],
        )
    assert new_level(connection, player, 1, SETS, "prices-7", dice.randrange) is None
    return sets


def test_the_older_set_of_a_company_comes_first(
    games: object, shared: psycopg.Connection, pool: ConnectionPool
) -> None:
    dice, firsts, orders = Random(7), Counter(), set()
    with pool.connection() as connection:
        for number in range(150):
            sets = draw(connection, dice, [], f"player {number}")
            assert sorted(sets) == list(range(1, SETS + 1))
            for newer, older in SHARED:
                assert sets.index(older) < sets.index(newer), sets
            firsts[sets[0]] += 1
            orders.add(tuple(sets))
    # Still by chance: each set without an older one can be the first.
    assert set(firsts) == {3, 5, 6}
    assert min(firsts.values()) > 30
    assert len(orders) > 50


def test_an_open_game_gets_its_spoiled_sets_last(
    games: object, shared: psycopg.Connection, pool: ConnectionPool
) -> None:
    """This game began before the rule. Its player saw set 1, so set 2 has no secrets left."""
    dice = Random(3)
    with pool.connection() as connection:
        for number in range(40):
            sets = draw(connection, dice, [1], f"player {number}")
            assert sets[-1] == 2, sets
            assert all(sets.index(old) < sets.index(new) for new, old in SHARED if new != 1)
            assert len(set(pairwise(sets))) == SETS - 1
