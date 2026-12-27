"""A complete level on the server, with a real database and made-up prices."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import psycopg
import pytest
from clicks import SKIPS
from made_up_market import add_ai_results, add_prices, made_up_round
from stock_engine.play import Order, play_round

from stock_app.game import Games, MovedError
from stock_app.position import RefusedError

BUY = [Order("A", "buy", 10)]


def rows(settings: dict[str, str], question: str) -> list[tuple]:
    with psycopg.connect(
        host=settings["PGHOST"], user=settings["PGUSER"], dbname=settings["PGDATABASE"]
    ) as connection:
        return connection.execute(question).fetchall()


def saved_days(settings: dict[str, str]) -> list[int]:
    return [row[0] for row in rows(settings, "SELECT day FROM game.days ORDER BY day")]


def finish(games: Games, player: str, level: int) -> None:
    games.start(player, level)
    for day in SKIPS:
        games.skip(player, level, day)


def at_the_same_time(*clicks: Callable[[], object]) -> list[object]:
    """What every click got: its answer, or its error."""
    together = Barrier(len(clicks))

    def one(click: Callable[[], object]) -> object:
        together.wait()
        try:
            return click()
        except (MovedError, RefusedError) as problem:
            return problem

    with ThreadPoolExecutor(len(clicks)) as pool:
        return list(pool.map(one, clicks))


def test_a_new_player_has_no_level(games: Games) -> None:
    assert games.position("ana") is None


def test_a_level_starts_with_all_the_money_on_day_1(games: Games) -> None:
    now = games.start("ana", 1)
    assert (now.level, now.day, now.finished) == (1, 1, False)
    assert now.portfolio.cash == 1_000_000


def test_a_complete_game_is_equal_to_the_engine(games: Games, settings: dict[str, str]) -> None:
    moves = [[] for _ in range(29)]
    moves[0] = [Order("A", "buy", 40), Order("C", "buy", 30)]
    moves[9] = [Order("A", "sell", 15), Order("E", "buy", 20)]
    moves[28] = [Order("C", "sell", 30)]
    games.start("ana", 1)
    for day, orders in enumerate(moves, start=1):
        games.play("ana", 1, day, orders)
    expected = play_round(made_up_round(1), moves)
    now = games.position("ana")
    assert now is not None
    assert now.finished
    assert now.days == expected
    assert rows(settings, "SELECT level, total FROM game.level_results") == [
        (1, expected[-1].total)
    ]


def test_the_player_continues_at_the_same_place(games: Games) -> None:
    games.start("ana", 1)
    after = games.play("ana", 1, 1, BUY)
    assert after.day == 2
    assert after.portfolio.shares("A") == 10
    assert games.position("ana") == after
    assert games.start("ana", 1) == after  # The start button again changes nothing.


def test_the_same_click_twice_counts_once(games: Games) -> None:
    games.start("ana", 1)
    games.play("ana", 1, 1, BUY)
    with pytest.raises(MovedError):
        games.play("ana", 1, 1, BUY)
    now = games.position("ana")
    assert now is not None
    assert now.day == 2
    assert now.portfolio.shares("A") == 10


@pytest.mark.parametrize(("level", "day"), [(1, 2), (1, 0), (1, 30), (1, -1), (2, 1)])
def test_only_the_current_day_can_be_played(games: Games, level: int, day: int) -> None:
    games.start("ana", 1)
    for click in (lambda: games.play("ana", level, day, []), lambda: games.skip("ana", level, day)):
        with pytest.raises(MovedError):
            click()
    now = games.position("ana")
    assert now is not None
    assert now.day == 1


def test_nothing_can_be_played_before_the_start(games: Games) -> None:
    with pytest.raises(MovedError):
        games.play("ana", 1, 1, [])


def test_skip_waits_5_days(games: Games, settings: dict[str, str]) -> None:
    games.start("ana", 1)
    assert games.skip("ana", 1, 1).day == 4  # Here the Joker asks.
    assert games.skip("ana", 1, 4).day == 9
    assert saved_days(settings) == [1, 2, 3, 4, 5, 6, 7, 8]


def test_skip_on_day_27_waits_three_days_and_finishes(
    games: Games, settings: dict[str, str]
) -> None:
    games.start("ana", 1)
    games.play("ana", 1, 1, BUY)
    for day in (2, 4, 9, 11, 16, 21):
        games.skip("ana", 1, day)
    games.play("ana", 1, 26, [])
    now = games.skip("ana", 1, 27)
    assert now.finished
    assert now.day == 30
    assert saved_days(settings) == list(range(1, 30))
    with pytest.raises(MovedError):
        games.play("ana", 1, 30, [])
    assert rows(settings, "SELECT total FROM game.level_results") == [(now.total,)]


@pytest.mark.parametrize(
    ("orders", "message"),
    [
        ([Order("A", "buy", 1_000)], "You don't have enough money for these orders."),
        ([Order("B", "sell", 1)], "You can't sell more shares than you have."),
        ([Order("A", "buy", 1), Order("A", "buy", 1)], "These orders are not possible."),
        ([Order("Z", "buy", 1)], "These orders are not possible."),
        ([Order("A", "buy", 0)], "These orders are not possible."),
    ],
)
def test_wrong_orders_save_nothing(
    games: Games, settings: dict[str, str], orders: list[Order], message: str
) -> None:
    games.start("ana", 1)
    with pytest.raises(RefusedError, match=message):
        games.play("ana", 1, 1, orders)
    assert saved_days(settings) == []
    assert games.play("ana", 1, 1, BUY).day == 2  # The same day can be played again.


def test_a_level_can_not_be_skipped_or_played_twice(games: Games) -> None:
    with pytest.raises(MovedError):
        games.start("ana", 2)
    games.start("ana", 1)
    with pytest.raises(MovedError):
        games.start("ana", 2)
    for day in SKIPS:
        games.skip("ana", 1, day)
    assert games.start("ana", 1).finished
    assert games.start("ana", 2).day == 1
    with pytest.raises(MovedError):
        games.start("ana", 1)


def test_a_level_without_ai_results_is_closed(games: Games, market: psycopg.Connection) -> None:
    finish(games, "ana", 1)
    add_prices(market, "prices-2", change=700)
    with pytest.raises(RefusedError, match="not open yet"):
        games.start("ana", 2)


def test_only_the_next_level_can_start(games: Games) -> None:
    finish(games, "ana", 1)
    for step in (0, 3, 4):
        with pytest.raises(MovedError):
            games.start("ana", step)
    assert games.start("ana", 2).step == 2


def test_two_players_never_touch_each_other(games: Games) -> None:
    games.start("ana", 1)
    games.start("bob", 1)
    games.play("ana", 1, 1, BUY)
    bob = games.position("bob")
    assert bob is not None
    assert bob.day == 1
    assert bob.portfolio.shares("A") == 0


def test_a_trade_and_a_skip_at_the_same_moment(games: Games, settings: dict[str, str]) -> None:
    for number in range(20):
        player = f"player-{number}"
        games.start(player, 1)
        answers = at_the_same_time(
            lambda player=player: games.play(player, 1, 1, BUY),
            lambda player=player: games.skip(player, 1, 1),
        )
        assert sum(isinstance(answer, MovedError) for answer in answers) == 1
        now = games.position(player)
        assert now is not None
        assert (now.day, now.portfolio.shares("A")) in [(2, 10), (4, 0)]


def test_two_starts_at_the_same_moment(games: Games, settings: dict[str, str]) -> None:
    answers = at_the_same_time(*[lambda: games.start("ana", 1)] * 4)
    assert answers == [games.position("ana")] * 4
    assert rows(settings, "SELECT count(*) FROM game.level_starts") == [(1,)]


def test_two_starts_of_the_next_level_at_the_same_moment(games: Games) -> None:
    for number in range(10):
        player = f"player-{number}"
        finish(games, player, 1)
        answers = at_the_same_time(*[lambda player=player: games.start(player, 2)] * 4)
        assert answers == [games.position(player)] * 4


def test_a_stop_before_the_result_saves_nothing(games: Games, settings: dict[str, str]) -> None:
    """The last days and the result are saved together, or not at all."""
    games.start("ana", 1)
    for day in SKIPS[:-1]:
        games.skip("ana", 1, day)
    with psycopg.connect(
        host=settings["PGHOST"], user=settings["PGUSER"], dbname=settings["PGDATABASE"]
    ) as connection:
        connection.execute("ALTER TABLE game.level_results ADD CONSTRAINT stop CHECK (total < 0)")
    with pytest.raises(psycopg.errors.CheckViolation):
        games.skip("ana", 1, 26)
    assert saved_days(settings) == list(range(1, 26))


def test_new_prices_never_change_a_started_level(games: Games, market: psycopg.Connection) -> None:
    games.start("ana", 1)
    before = games.play("ana", 1, 1, BUY)
    add_prices(market, "prices-2", change=700)
    add_ai_results(market, "ai-2", change=700)
    assert games.position("ana") == before
    assert games.play("ana", 1, 2, []).days[0] == before.days[0]
    assert games.start("bob", 1).versions == ("prices-2", "ai-2")


def test_no_level_is_open_if_the_ais_had_other_prices(
    games: Games, market: psycopg.Connection
) -> None:
    add_prices(market, "prices-2", change=700)
    with pytest.raises(RefusedError, match="not open yet"):
        games.start("ana", 1)
