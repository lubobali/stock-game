import csv
from pathlib import Path

import exchange_calendars
import pytest
from market import rows, weekdays
from stock_engine.best import BestPlay
from stock_engine.play import Order

from stock_prices import __main__ as command
from stock_prices.clean import Prices
from stock_prices.clues import clues_on
from stock_prices.load import load_prices
from stock_prices.plan import Plan
from stock_prices.rounds import Pick, pick_rounds
from stock_prices.tables import (
    Table,
    answer_key,
    level_clues,
    level_prices,
    levels,
    perfect_orders,
    silver,
    write,
)
from stock_prices.totals import perfect_total, to_round

STOCKS = ("AAA", "BBB", "CCC", "DDD", "EEE", "FFF")
SIZE = 300
PICK = Pick(7, ("BBB", "CCC", "AAA", "DDD", "EEE"), 251)


def prices(change_after: int | None = None) -> Prices:
    """Every stock moves in its own way. All days after `change_after` can be different."""
    cents = {
        stock: tuple(1000 + (day * (7 + number)) % 311 for day in range(SIZE))
        for number, stock in enumerate(STOCKS)
    }
    volume = {stock: tuple(100 + (day * 13) % 97 for day in range(SIZE)) for stock in STOCKS}
    if change_after is not None:
        cents = {
            s: v[: change_after + 1] + (9,) * (SIZE - change_after - 1) for s, v in cents.items()
        }
        volume = {
            s: v[: change_after + 1] + (9,) * (SIZE - change_after - 1) for s, v in volume.items()
        }
    return Prices(tuple(weekdays(SIZE)), cents, volume)


def test_silver_has_one_row_per_stock_and_day() -> None:
    table = silver(prices())
    assert table.columns == ("stock", "date", "cents", "volume")
    assert len(table.rows) == 6 * SIZE
    assert table.rows[0] == ("AAA", weekdays(1)[0], 1000, 100)


def test_levels_keep_the_random_order_as_a_to_e() -> None:
    names = {stock: stock.title() for stock in STOCKS}
    rows = levels([PICK], names, prices().days).rows
    assert [row[:4] for row in rows] == [
        (7, "A", "BBB", "Bbb"),
        (7, "B", "CCC", "Ccc"),
        (7, "C", "AAA", "Aaa"),
        (7, "D", "DDD", "Ddd"),
        (7, "E", "EEE", "Eee"),
    ]
    assert rows[0][4:] == (prices().days[251], prices().days[280])


def test_level_prices_go_from_day_minus_250_to_day_30() -> None:
    rows = level_prices([PICK], prices()).rows
    assert len(rows) == 5 * 281
    slot_a = [row for row in rows if row[1] == "A"]
    assert [row[2] for row in slot_a] == list(range(-250, 31))
    day_1 = slot_a[250 + 1]
    assert day_1 == (
        7,
        "A",
        1,
        prices().days[251],
        prices().cents["BBB"][251],
        prices().volume["BBB"][251],
    )


def test_level_clues_are_the_clues_of_the_30_days() -> None:
    rows = level_clues([PICK], prices()).rows
    assert len(rows) == 5 * 30
    expected = clues_on(prices().cents["BBB"][:252], prices().volume["BBB"][:252])
    assert rows[0] == (7, "A", 1, *vars(expected).values())


def test_the_clues_never_know_the_future() -> None:
    normal = level_clues([PICK], prices()).rows
    for day in (1, 2, 15, 29):
        changed = level_clues([PICK], prices(change_after=251 + day - 1)).rows
        assert [r for r in changed if r[2] <= day] == [r for r in normal if r[2] <= day]
        assert changed != normal


def test_perfect_orders_have_a_row_for_every_trading_day() -> None:
    game = to_round(prices(), PICK)
    best = perfect_total(game)
    assert isinstance(best, BestPlay)
    rows = perfect_orders([PICK], [game], [best]).rows
    assert {row[1] for row in rows} == set(range(1, 30))
    sides = {row[3] for row in rows}
    assert sides <= {"buy", "sell", "wait"}
    assert Order("BBB", "buy", 1).side in sides


def test_an_empty_clue_is_written_as_an_empty_field(tmp_path: Path) -> None:
    write(tmp_path / "x.csv", Table(("a", "b"), [(None, "c,d")]))
    assert (tmp_path / "x.csv").read_text() == 'a,b\n,"c,d"\n'


def test_the_complete_key_has_the_real_answer_of_the_engine() -> None:
    names = {stock: stock.title() for stock in STOCKS}
    game = to_round(prices(), PICK)
    best = perfect_total(game)
    assert isinstance(best, BestPlay)
    key = answer_key([PICK], prices(), names, "engine-1", [game], [best])
    assert key["perfect_answers"] == Table(
        ("level", "round_id", "limit", "engine", "total"),
        [(7, game.round_id, game.limit, "engine-1", best.total)],
    )
    assert best.total not in (game.limit, game.start_cash)
    assert key["silver"] == silver(prices())
    assert key["levels"] == levels([PICK], names, prices().days)
    assert key["level_prices"] == level_prices([PICK], prices())
    assert key["level_clues"] == level_clues([PICK], prices())
    assert key["perfect_orders"] == perfect_orders([PICK], [game], [best])


def test_the_engine_knows_the_stocks_only_as_a_to_e() -> None:
    assert to_round(prices(), PICK).stocks == ("A", "B", "C", "D", "E")


def test_the_command_writes_the_complete_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calendar = exchange_calendars.get_calendar("XNYS", start="2017-01-03", end="2018-06-29")
    days = [day.date() for day in calendar.sessions][:290]
    data = tmp_path / "data"
    (data / "yahoo").mkdir(parents=True)
    for stock in STOCKS:
        with (data / "yahoo" / f"{stock}.csv").open("w", newline="") as file:
            table = csv.DictWriter(file, list(rows(days)[0]))
            table.writeheader()
            table.writerows(rows(days))
    (tmp_path / "ENGINE_FINGERPRINT").write_text("engine-1\n")
    plan = Plan(1, 2, days[0], days[-1], {stock: stock.title() for stock in STOCKS})
    monkeypatch.setattr(command, "DATA", data)
    monkeypatch.setattr(command, "FOLDER", data / "yahoo")
    monkeypatch.setattr(command, "load_plan", lambda: plan)
    command.main("key")

    loaded = load_prices(plan, data / "yahoo")
    picks = pick_rounds(STOCKS, len(days), 1, 2)
    games = [to_round(loaded, pick) for pick in picks]
    best = [perfect_total(game) for game in games]
    key = answer_key(picks, loaded, plan.stocks, "engine-1", games, best)  # type: ignore[arg-type]
    files = {file.stem: file.read_text() for file in (data / "key").iterdir()}
    assert files.keys() == key.keys()
    for name, table in key.items():
        write(tmp_path / "expected.csv", table)
        assert files[name] == (tmp_path / "expected.csv").read_text(), name
