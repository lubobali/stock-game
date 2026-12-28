"""The new questions in the game: saved whole, asked by turns, and never with their answer."""

import json
from collections.abc import Iterator
from itertools import product
from random import Random

import psycopg
import pytest
from clicks import in_order
from copy_progress import bring_back, copy_progress
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool
from solver import solve
from stock_engine.play import Order
from test_copy_progress import empty
from test_copy_questions import connect
from test_game import rows

from stock_app.card_page import show_card, show_missed_card
from stock_app.cards import WORDS, Card, load, save
from stock_app.game import Games, MovedError
from stock_app.past import read_names, read_past
from stock_app.patterns import possible
from stock_app.position import Position, RefusedError
from stock_app.progress import Progress
from stock_app.question import Question
from stock_app.web import create_app

ANA = {"X-Forwarded-User": "ana"}
HIDDEN = {"answer", "moves", "company", "term", "lines", "trap", "about", "clues"}
HIDDEN |= {"shares", "value", "average_paid"}


@pytest.fixture
def plain(pool: ConnectionPool, games: Games) -> Games:
    """The real game with today's rules. Nobody answers by himself here."""
    return Games(pool, in_order)


@pytest.fixture
def client(plain: Games, pool: ConnectionPool) -> Iterator[TestClient]:
    with TestClient(create_app(Progress(pool), pool, plain), headers=ANA) as client:
        yield client


def on_day_4(games: Games, player: str = "ana") -> Position:
    games.start(player, 1)
    return games.skip(player, 1, 1)


def card_of(now: Position) -> Card:
    assert now.question
    assert now.question.card
    return now.question.card


def play_until(games: Games, kind: str, player: str = "ana") -> Position:
    """Games by chance, all answers right, until this kind of question waits."""
    for seed in range(60):
        own = Games(games._pool, Random(seed).randrange)
        who = f"{player}{seed}"
        for step in range(1, 4):
            now = own.start(who, step)
            now = own.play(who, step, 1, [Order(slot, "buy", 9) for slot in "ACE"])
            while not now.finished:
                if now.question:
                    if now.question.kind == kind:
                        return now
                    now = own.answer(who, step, now.day, now.question.answer)
                now = own.skip(who, step, now.day)
    raise LookupError(kind)


def test_a_new_game_asks_a_new_question(plain: Games, settings: dict[str, str]) -> None:
    now = on_day_4(plain)
    card = card_of(now)
    assert card.answer == now.question.answer
    [(kind, clues, saved)] = rows(settings, "SELECT kind, clues, card FROM game.questions")
    assert (kind, clues) == (card.kind, [])
    assert load(kind, card.answer, saved) == card


def test_a_saved_card_never_changes(plain: Games, market: psycopg.Connection) -> None:
    """Also if our words or limits are other ones later."""
    before = card_of(on_day_4(plain))
    market.execute("UPDATE market.level_clues SET risk = risk + 50")
    now = Games(plain._pool, in_order).position("ana")
    assert now
    assert card_of(now) == before


@pytest.mark.parametrize("kind", WORDS)
def test_every_card_can_be_saved(kind: str) -> None:
    cells = {"A": ((1, -1, 1), 10, 20), "C": ((1, 1, 1), 3, 4)}
    card = Card(kind, WORDS[kind], cells, "C", trap=False, about="KO", company="Coca-Cola")
    card = card._replace(moves={"A": (1, -2, 3)})
    assert load(kind, "C", json.loads(json.dumps(save(card)))) == card


def test_a_card_of_an_unknown_version_is_an_error() -> None:
    card = save(Card("uptrend", WORDS["uptrend"], {"A": (1, 2, 3, 4)}, "A"))
    with pytest.raises(ValueError, match="version"):
        load("uptrend", "A", card | {"version": 99})


def _names(found: object) -> Iterator[str]:
    if isinstance(found, dict):
        yield from found
    for one in found.values() if isinstance(found, dict) else found:
        if isinstance(one, dict | list):
            yield from _names(one)


def test_while_it_waits_no_reply_helps(plain: Games, client: TestClient) -> None:
    """Not the answer, no number of my stocks, and no price chart with a name."""
    now = on_day_4(plain)
    today = client.get("/api/state").json()["today"]
    assert HIDDEN & set(_names(today | {"question": None})) == set()
    assert today["solved"] is None
    assert not (HIDDEN - {"clues"}) & set(_names(today["question"]))
    assert [set(stock) for stock in today["stocks"]] == [{"slot", "name", "price"}] * 5
    assert today["question"]["kind"] == now.question.kind
    history = "/api/history?step=1&day=4&slot=A"
    assert client.get(history).status_code == 409
    for path in ("result?step=1", "example?step=1&day=4"):
        assert client.get(f"/api/{path}").status_code == 404
    assert client.post("/api/coach", json={"step": 1}).status_code == 404
    client.post("/api/answer", json={"step": 1, "day": 4, "slot": now.question.answer})
    assert client.get(history).status_code == 200
    assert "shares" in client.get("/api/state").json()["today"]["stocks"][0]


def test_the_page_gets_the_card(plain: Games, client: TestClient) -> None:
    card = card_of(on_day_4(plain))
    shown = client.get("/api/state").json()["today"]["question"]
    assert (shown["name"], shown["question"], shown["hint"]) == card.words[:3]
    assert [column["title"] for column in shown["columns"]] == [c.title for c in card.words.columns]
    assert shown["cells"] == json.loads(json.dumps(card.cells))


def test_a_player_finds_every_answer_on_the_page(plain: Games) -> None:
    """Our second solver reads only what the page gets."""
    kinds = set()
    bought = [Order("A", "buy", 10), Order("C", "buy", 10), Order("E", "buy", 12)]
    for seed, step in product(range(6), (1, 2, 3)):
        own, who = Games(plain._pool, Random(seed).randrange), f"p{seed}"
        own.start(who, step)
        now = own.play(who, step, 1, bought)
        while not now.finished:
            if now.question:
                kinds.add(now.question.kind)
                if now.question.card:
                    page = show_card(now.question.card).model_dump()
                    assert solve(page) == now.question.answer
                now = own.answer(who, step, now.day, now.question.answer)
            now = own.skip(who, step, now.day)
    assert len(kinds) >= 7


def test_the_chart_has_no_price_and_no_date(plain: Games, pool: ConnectionPool) -> None:
    """Only its form, from 0 to 1000. So nobody can look the prices up in it."""
    now = play_until(plain, "price chart")
    chart = card_of(now).chart
    assert chart
    seeds = {"X-Forwarded-User": _player_of(pool, now)}
    with TestClient(create_app(Progress(pool), pool, plain), headers=seeds) as client:
        shown = client.get("/api/state").json()["today"]["question"]
    assert set(shown["chart"]) == {"line", "marks"}
    line = shown["chart"]["line"]
    assert (min(line), max(line), len(line)) == (0, 1000, len(chart.prices))
    assert shown["chart"]["marks"] == list(chart.marks)
    for a, b, c, d in zip(chart.prices, chart.prices[1:], line, line[1:], strict=False):
        assert (b - a) * (d - c) >= 0


def _player_of(pool: ConnectionPool, now: Position) -> str:
    asked = "SELECT player FROM game.questions WHERE given IS NULL AND answer = %s AND kind = %s"
    with pool.connection() as connection:
        rows = connection.execute(asked, [now.question.answer, now.question.kind]).fetchall()
    return rows[-1][0]


def test_an_answer_that_is_not_on_the_card_costs_nothing(plain: Games) -> None:
    """The question about my money has only my stocks."""
    now = play_until(plain, "concentration")
    who = _player_of(plain._pool, now)
    assert set(card_of(now).cells) == {"A", "C", "E"}
    with pytest.raises(RefusedError, match="on the card"):
        plain.answer(who, now.step, now.day, "B")
    assert plain.position(who) == now


def test_after_the_answer_the_name_is_explained(plain: Games, client: TestClient) -> None:
    card = card_of(on_day_4(plain))
    body = {"step": 1, "day": 4, "slot": card.answer}
    solved = client.post("/api/answer", json=body).json()["today"]["solved"]
    assert (solved["name"], len(solved["lines"])) == (card.words.name, 1)
    assert client.get("/api/state").json()["today"]["solved"] == solved
    plain.play("ana", 1, 4, [])
    assert client.get("/api/state").json()["today"]["solved"] is None


def test_every_card_of_the_market_explains_every_stock(
    plain: Games, market: psycopg.Connection
) -> None:
    """Also after it was saved. So no answer can end in an error."""
    kinds, names = set(), dict.fromkeys("ABCDE", "Nike")
    for level, day in product((1, 2, 3), (4, 11, 21)):
        stocks = read_past(market, "prices-1", level, day)
        for card in possible(stocks, {"A": 9, "C": 9, "E": 12}, read_names(market, "prices-1")):
            saved = load(card.kind, card.answer, json.loads(json.dumps(save(card))))
            for given in card.cells:
                assert all(show_missed_card(saved, given, names).lines)
            kinds.add(card.kind)
    assert len(kinds) == 8
    assert "weekly return" in kinds


def test_a_wrong_answer_shows_both_stocks(plain: Games, client: TestClient) -> None:
    card = card_of(on_day_4(plain))
    given = next(slot for slot in card.cells if slot != card.answer)
    client.post("/api/answer", json={"step": 1, "day": 4, "slot": given})
    missed = client.get("/api/result?step=1").json()["question"]
    assert (missed["answer"], missed["given"], len(missed["lines"])) == (card.answer, given, 2)


def test_two_taps_are_one_answer(plain: Games) -> None:
    now = on_day_4(plain)
    plain.answer("ana", 1, 4, now.question.answer)
    with pytest.raises(MovedError):
        plain.answer("ana", 1, 4, now.question.answer)


def test_a_game_has_different_kinds(plain: Games, settings: dict[str, str]) -> None:
    now = on_day_4(plain)
    while not now.finished:
        if now.question:
            now = plain.answer("ana", 1, now.day, now.question.answer)
        now = plain.skip("ana", 1, now.day)
    kinds = [kind for (kind,) in rows(settings, "SELECT kind FROM game.questions")]
    assert len(set(kinds)) == len(kinds) == 3


def test_older_games_count_too(plain: Games, settings: dict[str, str]) -> None:
    """What came in game 1 does not come first in game 2."""
    first = on_day_4(plain).question.kind
    for step in (1, 2, 3):
        now = plain.start("ana", step) if step > 1 else plain.position("ana")
        now = now if now.question else plain.skip("ana", step, 1)
        wrong = next(slot for slot in card_or_all(now) if slot != now.question.answer)
        plain.answer("ana", step, 4, wrong)
    seen = {kind for (kind,) in rows(settings, "SELECT kind FROM game.questions")}
    plain.start("ana", 1, 2)
    assert first in seen
    assert plain.skip("ana", 1, 1, 2).question.kind not in seen


def card_or_all(now: Position) -> list[str]:
    return list(now.question.card.cells) if now.question.card else list("ABCDE")


def test_without_a_fair_card_the_older_question_comes(
    plain: Games, market: psycopg.Connection, client: TestClient
) -> None:
    """Every price is the same as always, so no card is fair. Only the usual move is different."""
    market.execute("UPDATE market.price_history SET cents = 5000")
    market.execute("UPDATE market.level_prices SET cents = 5000")
    market.execute("UPDATE market.level_clues SET risk = 100 + 10 * ascii(slot), high = 5000")
    now = on_day_4(Games(plain._pool, in_order))
    assert now.question
    assert (now.question.card, now.question.kind) == (None, "risk")
    shown = client.get("/api/state").json()["today"]["question"]
    assert set(shown) == {"kind", "clues", "numbers"}


def test_a_backup_brings_the_cards_back(
    plain: Games, pool: ConnectionPool, settings: dict[str, str], tmp_path: str
) -> None:
    before = on_day_4(plain)
    with connect(settings) as connection:
        file = copy_progress(connection, tmp_path)
    empty(pool)
    with connect(settings) as connection:
        bring_back(connection, file)
    assert plain.position("ana") == before


@pytest.mark.parametrize(
    "broken",
    ["UPDATE game.questions SET card = NULL", "UPDATE game.questions SET clues = '[[1, 2]]'"],
)
def test_a_question_is_a_card_or_has_clues(
    plain: Games, market: psycopg.Connection, broken: str
) -> None:
    assert isinstance(on_day_4(plain).question, Question)
    with pytest.raises(psycopg.errors.CheckViolation):
        market.execute(broken)


def test_no_stock_shows_its_prices_on_any_day_with_a_question(
    plain: Games, client: TestClient
) -> None:
    now = on_day_4(plain)
    for day in (4, 11, 21):
        while now.day < day:
            now = plain.skip("ana", 1, now.day)
        for slot in "ABCDE":
            history = f"/api/history?step=1&day={day}&slot={slot}"
            assert client.get(history).status_code == 409
        now = plain.answer("ana", 1, day, now.question.answer)


def test_the_day_never_stops_without_the_older_question(
    plain: Games, market: psycopg.Connection
) -> None:
    """Four stocks never move, so two hints always fit to more than one. A card is still fair."""
    market.execute("UPDATE market.level_clues SET risk = 100, high = 10000, activity = 100")
    market.execute("UPDATE market.price_history SET cents = 10000")
    market.execute(
        "UPDATE market.price_history AS price SET cents = 9000 FROM market.levels AS level"
        " JOIN market.level_prices AS today USING (version, level, slot)"
        " WHERE (level.level, level.slot, today.day) = (1, 'A', 1)"
        " AND price.stock = level.stock AND price.date < today.date - 9"
    )
    now = on_day_4(plain)
    for _ in range(2):
        assert card_of(now).answer == "A"
        now = plain.answer("ana", 1, now.day, "A")
        while not now.question and now.day < 11:
            now = plain.skip("ana", 1, now.day)
