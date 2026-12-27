"""What the ten questions read: only prices up to today."""

import psycopg
import pytest
from made_up_market import cents, date_of

from stock_app.facts import percent, read_facts
from stock_app.past import read_names, read_past
from stock_app.patterns import possible


@pytest.mark.parametrize("day", [4, 11, 21])
def test_the_prices_are_the_ones_of_that_day(market: psycopg.Connection, day: int) -> None:
    for slot, one in enumerate(read_past(market, "prices-1", 1, day).values()):
        assert one.stock == f"MADE1{'ABCDE'[slot]}"
        assert one.now == cents(1, slot, day)
        assert one.last == tuple(cents(1, slot, day - back) for back in range(5, -1, -1))
        assert one.week == one.last[0]
        assert one.calm == 21
        year = [cents(1, slot, d) for d in range(-400, day + 1) if date_of(d) >= _year_ago(day)]
        assert one.low == min(year)


def _year_ago(day: int):  # noqa: ANN202
    today = date_of(day)
    wanted = today.replace(year=today.year - 1)
    return max(date_of(d) for d in range(-400, day) if date_of(d) <= wanted)


@pytest.mark.parametrize("day", [4, 11, 21])
def test_they_are_the_same_numbers_as_on_the_page(market: psycopg.Connection, day: int) -> None:
    facts = read_facts(market, "prices-1", 1, day)
    for slot, one in read_past(market, "prices-1", 1, day).items():
        page = facts[slot]
        assert percent(one.last[-2], one.now) == page.today
        for name in ("week", "month", "year"):
            assert percent(getattr(one, name), one.now) == getattr(page, name)


def test_the_marks_of_the_chart_are_the_prices_in_the_table(market: psycopg.Connection) -> None:
    for one in read_past(market, "prices-1", 1, 11).values():
        assert one.chart
        assert [one.chart.prices[mark] for mark in one.chart.marks] == [
            one.quarter,
            one.month,
            one.now,
        ]
        assert len(one.chart.dates) == len(one.chart.prices)
        assert one.chart.dates[-1] == date_of(11)


@pytest.mark.parametrize("day", [4, 11, 21])
def test_no_later_price_changes_anything(market: psycopg.Connection, day: int) -> None:
    before = read_past(market, "prices-1", 1, day)
    market.execute("UPDATE market.level_prices SET cents = 2 * cents + day WHERE day > %s", [day])
    market.execute("UPDATE market.level_clues SET risk = 999, low = 1 WHERE day > %s", [day])
    market.execute("UPDATE market.price_history SET cents = 7 WHERE date > %s", [date_of(day)])
    assert read_past(market, "prices-1", 1, day) == before


def test_a_short_history_has_no_question_about_a_year(market: psycopg.Connection) -> None:
    market.execute("DELETE FROM market.price_history WHERE date < %s", [date_of(-90)])
    found = read_past(market, "prices-1", 1, 11)
    assert {(one.year, one.low) for one in found.values()} == {(None, None)}
    assert all(one.chart for one in found.values())
    market.execute("DELETE FROM market.price_history WHERE date < %s", [date_of(1)])
    found = read_past(market, "prices-1", 1, 11)
    assert {(one.month, one.quarter, one.chart) for one in found.values()} == {(None,) * 3}
    kinds = {card.kind for card in possible(found, {}, {})}
    assert kinds <= {"volatility", "weekly return"}


def test_an_unknown_level_has_no_prices(market: psycopg.Connection) -> None:
    with pytest.raises(LookupError):
        read_past(market, "prices-1", 99, 4)


def test_the_names_of_all_companies(market: psycopg.Connection) -> None:
    names = read_names(market, "prices-1")
    assert names["MADE2B"] == "Northwind Energy"
    assert len(names) == 15


def test_a_lower_price_from_before_the_year_does_not_count(market: psycopg.Connection) -> None:
    before = read_past(market, "prices-1", 1, 11)
    changed = market.execute(
        "UPDATE market.price_history SET cents = 1 WHERE date < %s AND date > %s",
        [_year_ago(11), date_of(-360)],
    )
    assert changed.rowcount > 0
    assert read_past(market, "prices-1", 1, 11) == before
