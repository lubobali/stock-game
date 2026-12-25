"""The check of every hour: are the saved games there, and can a level be started?"""

import psycopg
import pytest
from app_power import saved_days
from made_up_market import add_prices
from stock_engine.play import Order

from stock_app.game import Games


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


def test_lost_saved_games_are_a_problem(games: Games, market: psycopg.Connection) -> None:
    market.execute("DROP TABLE game.days CASCADE")
    with pytest.raises(psycopg.errors.UndefinedTable):
        saved_days(market)
