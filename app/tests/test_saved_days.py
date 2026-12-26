"""The check of every hour: are the saved games there, and can a level be started?"""

import psycopg
import pytest
from app_power import saved_days
from made_up_market import add_prices
from stock_engine.play import Order

from stock_app.game import Games

pytestmark = pytest.mark.cash_is_fine


def test_it_counts_the_saved_days(games: Games, market: psycopg.Connection) -> None:
    assert saved_days(market) == 0
    games.start("ana", 1)
    games.play("ana", 1, 1, [Order("A", "buy", 1)])
    games.skip("ana", 1, 2)
    assert saved_days(market) == 6


@pytest.mark.parametrize(
    "problem",
    [
        "UPDATE market.live SET version = NULL",
        "UPDATE market.ai_live SET version = NULL",
        "DELETE FROM market.history_of",
        "DELETE FROM market.ai_results",
    ],
)
def test_a_game_that_nobody_can_play_is_a_problem(
    games: Games, market: psycopg.Connection, problem: str
) -> None:
    market.execute(problem)
    with pytest.raises(RuntimeError, match="no level is open"):
        saved_days(market)


def test_new_prices_without_their_ai_results_are_a_problem(
    games: Games, market: psycopg.Connection
) -> None:
    add_prices(market, "prices-2", change=700)
    with pytest.raises(RuntimeError, match="no level is open"):
        saved_days(market)


def test_it_counts_levels_and_not_rows(
    games: Games, market: psycopg.Connection, capsys: pytest.CaptureFixture
) -> None:
    saved_days(market)
    assert capsys.readouterr().out == "Open levels: 3\n"


LEVEL_2 = "WHERE level = 2 AND"


@pytest.mark.parametrize(
    "problem",
    [
        f"DELETE FROM market.ai_days {LEVEL_2} player = 'Grok' AND day = 1",
        f"DELETE FROM market.ai_results {LEVEL_2} player = 'Random'",
        f"DELETE FROM market.level_prices {LEVEL_2} slot = 'C' AND day = 17",
        f"DELETE FROM market.level_clues {LEVEL_2} slot = 'E' AND day = 29",
        f"DELETE FROM market.levels {LEVEL_2} slot = 'A'",
        "DELETE FROM market.perfect_answers WHERE level = 2",
        "UPDATE market.ai_results SET round_id = 'other prices' WHERE level = 2",
        "DELETE FROM market.price_history WHERE stock = 'MADE2B'",
        "DELETE FROM market.ai_results WHERE level = 2",
    ],
)
def test_one_missing_part_of_a_level_is_a_problem(
    games: Games, market: psycopg.Connection, problem: str
) -> None:
    assert market.execute(problem).rowcount > 0
    with pytest.raises(RuntimeError, match="level 2 is not complete"):
        saved_days(market)


def test_lost_saved_games_are_a_problem(games: Games, market: psycopg.Connection) -> None:
    market.execute("DROP TABLE game.days CASCADE")
    with pytest.raises(psycopg.errors.UndefinedTable):
        saved_days(market)
