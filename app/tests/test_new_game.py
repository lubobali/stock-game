"""Game Over, and a new game with levels the player has not seen."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from clicks import app_in_order
from fastapi.testclient import TestClient
from made_up_market import add_ai_results, add_prices
from psycopg_pool import ConnectionPool
from test_hearts import bots, wait

from stock_app.game import Games, MovedError
from stock_app.position import Position, RefusedError

Get = Callable[[str], dict]


@pytest.fixture
def get(games: Games, pool: ConnectionPool) -> Get:
    app = app_in_order(pool)
    client = TestClient(app, headers={"X-Forwarded-User": "ana"})
    return lambda path: client.get(f"/api/{path}").json()


@pytest.fixture
def five_levels(market: psycopg.Connection) -> psycopg.Connection:
    """In all of them every bot is better than a player who does nothing."""
    add_prices(market, "prices-5", levels=5, change=10)
    add_ai_results(market, "ai-5", levels=5, change=10)
    for level in range(1, 6):
        bots(market, *[1_100_000] * 4, level=level)
    return market


def play(games: Games, step: int, game: int = 1, player: str = "ana") -> None:
    games.start(player, step, game)
    for day in range(1, 30, 5):
        games.skip(player, step, day, game)


def lose(games: Games, game: int = 1) -> None:
    for step in (1, 2, 3):
        play(games, step, game)


def now(games: Games) -> Position:
    found = games.position("ana")
    assert found
    return found


def test_without_hearts_no_next_level_opens(
    games: Games, five_levels: psycopg.Connection, get: Get
) -> None:
    """The owner lost the last heart and could play on. This test is for that."""
    lose(games)
    state = get("state")
    assert (state["hearts"], state["over"]) == (0, "lost")
    assert (state["next_game"], state["next_level"], state["today"]) == (2, 1, None)
    with pytest.raises(MovedError):
        games.start("ana", 4)


def test_a_new_game_has_full_hearts_and_unseen_levels(
    games: Games, five_levels: psycopg.Connection, get: Get
) -> None:
    lose(games)
    new = games.start("ana", 1, 2)
    assert (new.game, new.step, new.level, new.practice, new.total) == (2, 1, 4, False, 1_000_000)
    state = get("state")
    assert (state["hearts"], state["over"], state["scores"]) == (3, None, None)
    assert (state["today"]["game"], state["today"]["level"]) == (2, 1)
    play(games, 1, 2)
    assert get("state")["hearts"] == 2


def test_seen_levels_come_back_only_when_nothing_is_new(
    games: Games, five_levels: psycopg.Connection
) -> None:
    lose(games)
    levels = []
    for step in (1, 2, 3):
        play(games, step, 2)
        levels.append((now(games).level, now(games).practice))
    assert levels == [(4, False), (5, False), (1, True)]
    third = games.start("ana", 1, 3)
    assert (third.level, third.practice) == (1, True)  # All were seen, so it is one of all.


def test_another_player_changes_nothing(games: Games, five_levels: psycopg.Connection) -> None:
    play(games, 1, player="ben")
    assert games.start("ana", 1).level == 1


def test_all_levels_with_a_heart_left_is_won(
    games: Games, five_levels: psycopg.Connection, get: Get
) -> None:
    for step in range(1, 6):
        bots(five_levels, 1, 1, 1, 1, level=step)
        assert get("state")["over"] is None
        play(games, step)
    state = get("state")
    assert (state["over"], state["hearts"], state["next_game"]) == ("won", 3, 2)


def test_the_last_heart_in_the_last_level_is_lost(
    games: Games, market: psycopg.Connection, get: Get
) -> None:
    """Four levels passed, and three times too few bots in level 5."""
    add_prices(market, "prices-7", levels=7, change=10)
    add_ai_results(market, "ai-7", levels=7, change=10)
    for level in range(1, 8):
        bots(market, *[1 if level < 5 else 1_100_000] * 4, level=level)
        assert get("state")["over"] is None
        play(games, level)
    state = get("state")
    assert (state["over"], state["scores"]["passed"], state["scores"]["tries"]) == ("lost", 4, 7)


def test_a_game_without_more_sets_says_so(games: Games, get: Get) -> None:
    """The made-up market has 3 sets. The real one has 100, and a game needs 7 at most."""
    for step in (1, 2, 3):
        play(games, step)
    assert get("state")["over"] is None
    with pytest.raises(RefusedError, match="no more stocks"):
        games.start("ana", 4)


def test_no_new_game_in_the_middle(games: Games, five_levels: psycopg.Connection) -> None:
    games.start("ana", 1)
    with pytest.raises(MovedError):
        games.start("ana", 1, 2)
    play(games, 1)
    with pytest.raises(MovedError):
        games.start("ana", 1, 2)


def test_an_old_click_never_plays_in_the_new_game(
    games: Games, five_levels: psycopg.Connection
) -> None:
    """Level 1, day 1 is in both games. The old window still shows the first one."""
    lose(games)
    games.start("ana", 1, 2)
    with pytest.raises(MovedError):
        games.skip("ana", 1, 1)
    assert (now(games).game, now(games).day) == (2, 1)


def test_two_clicks_start_one_new_game(games: Games, five_levels: psycopg.Connection) -> None:
    lose(games)
    with ThreadPoolExecutor(8) as together:
        found = list(together.map(lambda _: games.start("ana", 1, 2), range(8)))
    assert {(one.game, one.step, one.level) for one in found} == {(2, 1, 4)}
    rows = five_levels.execute("SELECT count(*) FROM game.level_starts WHERE game > 1").fetchone()
    assert rows == (1,)


def test_the_scores_show_one_game_at_a_time(
    games: Games, five_levels: psycopg.Connection, get: Get
) -> None:
    lose(games)
    bots(five_levels, 1, 1, 1, 1, level=4)
    play(games, 1, 2)
    games.start("ana", 2, 2)
    new, old = get("scores"), get("scores?game=1")
    assert (new["game"], [one["step"] for one in new["levels"]]) == (2, [1])
    assert (old["game"], [one["step"] for one in old["levels"]]) == (1, [1, 2, 3])
    assert (new["playing"]["level"], old["playing"]) == (2, None)
    assert new["games"] == old["games"]
    assert [(one["game"], one["tries"], one["passed"], one["over"]) for one in new["games"]] == [
        (2, 1, 1, None),
        (1, 3, 0, "lost"),
    ]
    assert new["best"] == 2


def test_the_result_is_of_the_right_game(
    games: Games, five_levels: psycopg.Connection, get: Get
) -> None:
    lose(games)
    bots(five_levels, 1, 1, 1, 1, level=4)
    play(games, 1, 2)
    old, new = get("result?step=1"), get("result?step=1&game=2")
    assert (old["passed"], old["hearts"], old["beaten"]) == (False, 2, 0)
    assert (new["passed"], new["hearts"], new["beaten"]) == (True, 3, 4)


def test_games_from_before_this_change_open(
    games: Games, market: psycopg.Connection, get: Get
) -> None:
    """Then there was no `step`. The app adds it when it starts."""
    wait(games, 1)
    games.start("ana", 2)
    games.skip("ana", 2, 1)
    before = (get("state"), get("result?step=1"), get("scores"), now(games))
    market.execute("ALTER TABLE game.level_starts DROP COLUMN step")
    games.create_tables()
    assert (get("state"), get("result?step=1"), get("scores"), now(games)) == before
    assert games.skip("ana", 2, 6).day == 11
