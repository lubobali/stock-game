"""The result of a level and all scores of a player, with a game that is calculated by hand."""

from collections.abc import Callable, Iterator

import psycopg
import pytest
from clicks import SKIPS, app_in_order
from fastapi.testclient import TestClient
from made_up_market import AIS, NAMES, SLOTS, add_ai_results, add_prices, date_of
from psycopg_pool import ConnectionPool

from stock_app.game import Games
from stock_app.market import read_round

ANA = {"X-Forwarded-User": "ana"}
BEN = {"X-Forwarded-User": "ben"}


@pytest.fixture
def client(games: Games, pool: ConnectionPool) -> Iterator[TestClient]:
    with TestClient(app_in_order(pool), headers=ANA) as client:
        yield client


def easy_prices(market: psycopg.Connection) -> None:
    """Every stock costs $100 on all days, but A costs $110 on day 2 and $120 from day 3.

    On level 2, B costs only $90 from day 5.
    """
    market.execute("UPDATE market.level_prices SET cents = 10000")
    market.execute("UPDATE market.level_prices SET cents = 11000 WHERE slot = 'A' AND day = 2")
    market.execute("UPDATE market.level_prices SET cents = 12000 WHERE slot = 'A' AND day > 2")
    market.execute(
        "UPDATE market.level_prices SET cents = 9000 WHERE level = 2 AND slot = 'B' AND day >= 5"
    )
    # Results count only for exactly these prices.
    for level in (1, 2, 3):
        fits = [read_round(market, "prices-1", level).round_id, level]
        for table in ("ai_results", "perfect_answers"):
            market.execute(f"UPDATE market.{table} SET round_id = %s WHERE level = %s", fits)


def bots(market: psycopg.Connection, level: int, *totals: int) -> None:
    for name, total in zip(AIS, totals, strict=True):
        market.execute(
            "UPDATE market.ai_results SET total = %s WHERE level = %s AND player = %s",
            [total, level, name],
        )


def play(
    client: TestClient,
    level: int,
    moves: dict[int, list[tuple[str, str, int]]],
    last: int = 29,
) -> None:
    client.post("/api/start", json={"step": level})
    for day in range(1, last + 1):
        orders = [{"slot": a, "side": b, "shares": c} for a, b, c in moves.get(day, [])]
        body = {"step": level, "day": day, "orders": orders}
        assert client.post("/api/play", json=body).status_code == 200


def my_place(client: TestClient) -> int:
    race = client.get("/api/state").json()["today"]["race"]
    return next(racer["place"] for racer in race if racer["name"] == "You")


def test_a_level_calculated_by_hand(client: TestClient, market: psycopg.Connection) -> None:
    """A: 10 bought for $1,000, 4 sold for $440, 6 left are worth $720. Together +$160."""
    easy_prices(market)
    bots(market, 1, 1_020_000, 1_016_000, 990_000, 1_000_000)
    market.execute("UPDATE market.perfect_answers SET total = 1200000")
    for day, problem in ((4, "too long"), (7, "against the rules"), (9, "too long")):
        market.execute(
            "UPDATE market.ai_days SET status = 'broken', problem = %s"
            " WHERE level = 1 AND player = 'Grok' AND day = %s",
            [problem, day],
        )
    play(client, 1, {1: [("A", "buy", 10), ("B", "buy", 5)], 2: [("A", "sell", 4)]})
    result = client.get("/api/result?step=1").json()
    random = result.pop("random")
    assert result == {
        "step": 1,
        "level": 1,
        "practice": False,
        "first_date": str(date_of(1)),
        "last_date": str(date_of(30)),
        "total": 1_016_000,
        "cash": 1_016_000 - 6 * 12_000 - 5 * 10_000,
        "profit": 16_000,
        "place": 2,
        "beaten": 2,
        "best": 1_200_000,
        "do_nothing": 1_000_000,
        "race": [
            {"name": "ChatGPT", "total": 1_020_000, "profit": 20_000, "place": 1}
            | {"possible": 1_000, "waits": {}},
            {"name": "You", "total": 1_016_000, "profit": 16_000, "place": 2}
            | {"possible": 800, "waits": {}},
            {"name": "Claude", "total": 1_016_000, "profit": 16_000, "place": 2}
            | {"possible": 800, "waits": {}},
            {"name": "DeepSeek", "total": 1_000_000, "profit": 0, "place": 4}
            | {"possible": None, "waits": {}},
            {"name": "Grok", "total": 990_000, "profit": -10_000, "place": 5}
            | {"possible": None, "waits": {"against the rules": 1, "too long": 2}},
        ],
        "stocks": [
            {"name": NAMES[0], "trades": 2, "bought": 10, "sold": 4, "left": 6, "profit": 16_000},
            {"name": NAMES[1], "trades": 1, "bought": 5, "sold": 0, "left": 5, "profit": 0},
            *(
                {"name": name, "trades": 0, "bought": 0, "sold": 0, "left": 0, "profit": 0}
                for name in NAMES[2:]
            ),
        ],
        "day": 30,
        "stopped": False,
        "passed": True,
        "bots": 1,
        "why": None,
        "question": None,
        "names": dict(zip("ABCDE", NAMES, strict=True)),
        "hearts": 3,
        "worst": None,
    }
    found = market.execute(
        "SELECT total FROM market.ai_results WHERE level = 1 AND player = 'Random'"
    ).fetchone()
    assert (random,) == found


def test_all_scores_calculated_by_hand(client: TestClient, market: psycopg.Connection) -> None:
    """Level 1 is +$160. Level 2 is -$90: B falls from $100 to $90 on day 5."""
    easy_prices(market)
    # The first stock of level 2 is the same company as the first one of level 1.
    market.execute("UPDATE market.levels SET stock = 'MADE1A' WHERE level = 2 AND slot = 'A'")
    bots(market, 1, 1_020_000, 1_016_000, 990_000, 1_000_000)
    bots(market, 2, 980_000, 1_050_000, 980_000, 995_000)
    play(client, 1, {1: [("A", "buy", 10)], 2: [("A", "sell", 4)]})
    play(client, 2, {1: [("B", "buy", 10)], 2: [("A", "buy", 1)], 3: [("A", "sell", 1)]})
    client.post("/api/start", json={"step": 3})
    client.post("/api/skip", json={"step": 3, "day": 1})
    place = my_place(client)
    scores = client.get("/api/scores").json()
    # Level 2: B loses 10 x $10, and A is bought for $110 and sold for $120.
    assert scores == {
        "profit": 16_000 - 9_000,
        "average": 35,  # (1.60% - 0.90%) / 2
        "levels": [
            {"step": 1, "level": 1, "practice": False, "passed": True}
            | {"profit": 16_000, "place": 2, "beaten": 2},
            {"step": 2, "level": 2, "practice": False, "passed": True}
            | {"profit": -9_000, "place": 3, "beaten": 2},
        ],
        "bots": [
            {"name": "ChatGPT", "won": 1, "tied": 0},
            {"name": "Claude", "won": 0, "tied": 1},
            {"name": "Grok", "won": 2, "tied": 0},
            {"name": "DeepSeek", "won": 1, "tied": 0},
        ],
        "stocks": [
            {"name": NAMES[0], "levels": 2, "trades": 4, "bought": 11, "sold": 5, "left": 6}
            | {"profit": 17_000},
            {"name": NAMES[1], "levels": 1, "trades": 1, "bought": 10, "sold": 0, "left": 10}
            | {"profit": -10_000},
        ],
        "playing": {"step": 3, "level": 3, "day": 4, "profit": 0, "last_day": 0, "place": place},
        "game": 1,
        "best": 1,
        "games": [{"game": 1, "tries": 2, "passed": 2, "profit": 7_000, "over": None}],
    }


def test_the_stocks_together_are_exactly_the_profit(client: TestClient) -> None:
    moves = {
        1: [("A", "buy", 21), ("C", "buy", 17), ("E", "buy", 9)],
        4: [("A", "sell", 20), ("B", "buy", 13)],
        11: [("C", "sell", 17), ("D", "buy", 7)],
        12: [("C", "buy", 3), ("A", "buy", 2)],
        29: [("E", "sell", 9)],
    }
    play(client, 1, moves)
    result = client.get("/api/result?step=1").json()
    assert sum(stock["profit"] for stock in result["stocks"]) == result["profit"] != 0
    for number, slot in enumerate(SLOTS):
        ordered = [order for orders in moves.values() for order in orders if order[0] == slot]
        stock = result["stocks"][number]
        assert stock["trades"] == len(ordered)
        assert stock["bought"] == sum(count for _, side, count in ordered if side == "buy")
        assert stock["sold"] == sum(count for _, side, count in ordered if side == "sell")
        assert stock["left"] == stock["bought"] - stock["sold"]


def test_the_open_level_shows_the_profit_so_far(client: TestClient) -> None:
    client.post("/api/start", json={"step": 1})
    order = {"slot": "A", "side": "buy", "shares": 40}
    client.post("/api/play", json={"step": 1, "day": 1, "orders": [order]})
    assert client.get("/api/scores").json()["playing"]["last_day"] != 0
    client.post("/api/skip", json={"step": 1, "day": 2})
    before = client.get("/api/state").json()["today"]["profit"]
    now = client.post("/api/play", json={"step": 1, "day": 4, "orders": []}).json()["today"]
    scores = client.get("/api/scores").json()
    assert now["profit"] != 0
    assert scores["playing"] == {
        "step": 1,
        "level": 1,
        "day": now["day"],
        "profit": now["profit"],
        "last_day": now["profit"] - before,
        "place": my_place(client),
    }
    assert scores["profit"] == now["profit"]
    assert scores["levels"] == []


def test_the_last_day_calculated_by_hand(client: TestClient, market: psycopg.Connection) -> None:
    """10 of A win $10 each on day 2. Then 4 are sold, and 6 win $10 each on day 3."""
    easy_prices(market)
    client.post("/api/start", json={"step": 1})
    found = [client.get("/api/scores").json()["playing"]]
    for day, side, shares in ((1, "buy", 10), (2, "sell", 4)):
        order = {"slot": "A", "side": side, "shares": shares}
        client.post("/api/play", json={"step": 1, "day": day, "orders": [order]})
        found.append(client.get("/api/scores").json()["playing"])
    assert [one["last_day"] for one in found] == [None, 10_000, 6_000]
    assert [one["profit"] for one in found] == [0, 10_000, 16_000]


def test_the_score_is_finished_levels_and_the_open_one(
    client: TestClient, market: psycopg.Connection
) -> None:
    """Level 1 is +$160. On level 2, 10 of B fall from $100 to $90: -$100. Together +$60."""
    easy_prices(market)
    play(client, 1, {1: [("A", "buy", 10)], 2: [("A", "sell", 4)]})
    client.post("/api/start", json={"step": 2})
    order = {"slot": "B", "side": "buy", "shares": 10}
    client.post("/api/play", json={"step": 2, "day": 1, "orders": [order]})
    assert client.get("/api/scores").json()["profit"] == 16_000
    for day in (2, 4):
        client.post("/api/skip", json={"step": 2, "day": day})
    scores = client.get("/api/scores").json()
    assert scores["playing"]["profit"] == -10_000
    assert scores["profit"] == 6_000
    assert scores["average"] == 160  # Only finished levels have an average.


def test_a_level_that_ends_right_now_counts_once(
    client: TestClient, market: psycopg.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The level is finished in another window, just after a page has read the saved days."""
    play(client, 1, {1: [("A", "buy", 10)]}, last=28)
    paths = {"position": "/api/state", "levels": "/api/scores"}
    before = {path: client.get(path).json() for path in paths.values()}
    assert before["/api/scores"]["profit"] != 0
    assert before["/api/state"]["scores"] is None
    for question, path in paths.items():
        really = getattr(Games, question)

        def then_the_last_day(
            games: Games, player: str, *game: int, really: Callable = really
        ) -> object:
            found = really(games, player, *game)
            games.play(player, 1, 29, [])
            return found

        with monkeypatch.context() as other_window:
            other_window.setattr(Games, question, then_the_last_day)
            assert client.get(path).json() == before[path]
        assert len(client.get("/api/scores").json()["levels"]) == 1
        market.execute("DELETE FROM game.level_results")
        market.execute("DELETE FROM game.days WHERE day = 29")


def test_only_the_perfect_result_is_100_percent(
    client: TestClient, market: psycopg.Connection
) -> None:
    """The profit is $1,800. One cent less than the best is 99.99%, and 2/3 is rounded up."""
    easy_prices(market)
    play(client, 1, {1: [("A", "buy", 90)]})
    for best, possible in ((1_180_000, 10_000), (1_180_001, 9_999), (1_270_000, 6_667)):
        market.execute("UPDATE market.perfect_answers SET total = %s", [best])
        race = client.get("/api/result?step=1").json()["race"]
        assert [one["possible"] for one in race if one["name"] == "You"] == [possible]


def test_a_new_player_has_empty_scores(client: TestClient) -> None:
    empty = {"profit": 0, "average": None, "levels": [], "stocks": [], "playing": None}
    scores = client.get("/api/scores").json()
    assert scores.items() >= (empty | {"game": 1, "best": None}).items()
    assert [bot["won"] for bot in scores["bots"]] == [0, 0, 0, 0]


def test_a_level_has_no_result_before_its_end(client: TestClient) -> None:
    assert client.get("/api/result?step=1").status_code == 404
    client.post("/api/start", json={"step": 1})
    for day in SKIPS[:-1]:
        client.post("/api/skip", json={"step": 1, "day": day})
        assert client.get("/api/result?step=1").status_code == 404
        assert client.get("/api/scores").json()["levels"] == []
    for wrong in ("0", "2", "101", "x"):
        assert client.get(f"/api/result?step={wrong}").status_code in (404, 422)


def test_the_result_of_another_player_is_private(client: TestClient) -> None:
    play(client, 1, {1: [("A", "buy", 10)]})
    assert client.get("/api/result?step=1").status_code == 200
    assert client.get("/api/result?step=1", headers=BEN).status_code == 404
    assert client.get("/api/scores", headers=BEN).json()["levels"] == []
    assert client.get("/api/scores?player=ana", headers=BEN).json()["levels"] == []
    nobody = {"X-Forwarded-User": ""}
    for path in ("scores", "result?step=1"):
        assert client.get(f"/api/{path}", headers=nobody).status_code == 401


def test_old_scores_keep_their_prices_and_bots(
    client: TestClient, market: psycopg.Connection
) -> None:
    play(client, 1, {1: [("A", "buy", 10)]})
    before = client.get("/api/result?step=1").json(), client.get("/api/scores").json()
    add_prices(market, "prices-2", change=700)
    add_ai_results(market, "ai-2", change=700)
    after = client.get("/api/result?step=1").json(), client.get("/api/scores").json()
    assert after == before


def test_a_result_without_its_perfect_answer_is_an_error(
    client: TestClient, market: psycopg.Connection
) -> None:
    """The perfect answer must be the one of exactly these prices."""
    play(client, 1, {})
    market.execute("UPDATE market.perfect_answers SET round_id = 'other' WHERE level = 1")
    with pytest.raises(LookupError):
        client.get("/api/result?step=1")


def test_the_state_says_if_there_are_scores(client: TestClient) -> None:
    assert client.get("/api/state").json()["scores"] is None
    play(client, 1, {1: [("A", "buy", 10)]})
    total = client.get("/api/result?step=1").json()["profit"]
    assert client.get("/api/state").json()["scores"] == {"tries": 1, "passed": 1, "profit": total}
    client.post("/api/start", json={"step": 2})
    assert client.get("/api/state").json()["scores"] == {"tries": 1, "passed": 1, "profit": total}
