"""The numbers in the Joker's questions: the ones of today, rounded once, and never a later one."""

from datetime import date
from fractions import Fraction

import psycopg
import pytest
from made_up_market import cents, date_of

from stock_app.facts import read_facts


def tenths(exact: Fraction) -> int:
    """Half away from zero, written in another way than in the app."""
    size = int(abs(exact) * 10 + Fraction(1, 2))
    return size if exact >= 0 else -size


def percent(level: int, slot: int, day: int, before: int) -> int:
    old = cents(level, slot, before)
    return tenths(Fraction(100 * (cents(level, slot, day) - old), old))


def day_of(wanted: date) -> int:
    """The last trading day that is not after this date."""
    return max(day for day in range(-400, 31) if date_of(day) <= wanted)


@pytest.mark.parametrize("day", [1, 11, 21])
def test_the_numbers_are_the_ones_of_that_day(market: psycopg.Connection, day: int) -> None:
    found = read_facts(market, "prices-1", 1, day)
    assert list(found) == ["A", "B", "C", "D", "E"]
    now = date_of(day)
    month_ago = day_of(date(now.year - (now.month == 1), (now.month - 2) % 12 + 1, now.day))
    year_ago = day_of(now.replace(year=now.year - 1))
    for slot, facts in enumerate(found.values()):
        assert facts.today == percent(1, slot, day, day - 1)
        assert facts.week == percent(1, slot, day, day - 5)
        assert facts.month == percent(1, slot, day, month_ago)
        assert facts.year == percent(1, slot, day, year_ago)
        high = max(cents(1, slot, d) for d in range(-60, day + 1))
        assert facts.high == tenths(Fraction(100 * (high - cents(1, slot, day)), high))
        assert (facts.calm, facts.busy) == (21, 15)  # The made-up clues: 2.10% a day, 1.5 times.


@pytest.mark.parametrize("day", [1, 11, 21])
def test_no_later_price_changes_anything(market: psycopg.Connection, day: int) -> None:
    before = read_facts(market, "prices-1", 1, day)
    market.execute("UPDATE market.level_prices SET cents = 2 * cents + day WHERE day > %s", [day])
    market.execute("UPDATE market.level_clues SET risk = 999, high = 1 WHERE day > %s", [day])
    market.execute("UPDATE market.price_history SET cents = 7 WHERE date > %s", [date_of(day)])
    assert read_facts(market, "prices-1", 1, day) == before


def test_the_order_in_the_table_does_not_matter(market: psycopg.Connection) -> None:
    before = read_facts(market, "prices-1", 1, 11)
    market.execute("CREATE TEMP TABLE turned AS SELECT * FROM market.price_history")
    market.execute("TRUNCATE market.price_history")
    market.execute(
        "INSERT INTO market.price_history SELECT * FROM turned ORDER BY md5(stock || date)"
    )
    # An index would sort the rows by luck.
    market.execute("SET enable_indexscan = off")
    market.execute("SET enable_bitmapscan = off")
    assert read_facts(market, "prices-1", 1, 11) == before


def test_a_short_history_has_no_number_for_a_year(market: psycopg.Connection) -> None:
    market.execute("DELETE FROM market.price_history WHERE date < %s", [date_of(-60)])
    found = read_facts(market, "prices-1", 1, 1)
    assert {facts.year for facts in found.values()} == {None}
    assert None not in {facts.month for facts in found.values()}


def test_a_day_without_usual_trading_has_no_number(market: psycopg.Connection) -> None:
    market.execute("UPDATE market.level_clues SET activity = NULL WHERE slot = 'C'")
    found = read_facts(market, "prices-1", 1, 1)
    assert [slot for slot, facts in found.items() if facts.busy is None] == ["C"]


def test_an_unknown_level_has_no_numbers(market: psycopg.Connection) -> None:
    with pytest.raises(LookupError):
        read_facts(market, "prices-1", 99, 1)
