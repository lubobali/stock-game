"""The library of old examples: every number, and no day of a set that people play."""

from datetime import date, timedelta

import psycopg
import pytest
from build_library import build, examples_of, facts_on, let_read
from check_library import problems
from made_up_market import date_of

DAYS = [date(2015, 1, 1) + timedelta(n) for n in range(400)]
AT = 380
# $100 every day and always 1,000 shares, only the last days are different.
QUIET = [(day, 10_000, 1_000) for day in DAYS]


def with_prices(**changes: int) -> list[tuple[date, int, int]]:
    """`d5=9_000` is the price 5 days before the day of the example, `a10` 10 days after it."""
    rows = list(QUIET)
    for name, cents in changes.items():
        at = AT + int(name[1:]) * (1 if name[0] == "a" else -1)
        rows[at] = (rows[at][0], cents, rows[at][2])
    return rows


def test_an_example_calculated_by_hand() -> None:
    rows = with_prices(d380=8_000, d30=12_500, d5=9_000, d1=10_100, d0=9_900, a10=10_395)
    rows[AT] = (rows[AT][0], 9_900, 2_500)
    [one] = [one for one in examples_of(rows, set()) if one.date == DAYS[AT]]
    # Today -200/10100, the week +900/9000, and a month ago (31 days) it was still $100.
    assert one.facts[:4] == (-20, 100, -10, -10)
    # The changes of 30 days: 20 (from 125), 11.11, 1.0, 1.98 and 10 percent, the sum is 44.09.
    assert one.facts.calm == 15
    assert one.facts.high == 208  # $26 below $125
    assert one.facts.busy == 25
    assert (one.after, one.ended) == (50, DAYS[AT + 10])


def test_later_prices_change_only_what_happened_after() -> None:
    before = facts_on(QUIET, AT)
    assert facts_on(with_prices(a1=1, a5=99_999, a10=5), AT) == before


def test_a_played_day_removes_every_example_that_shows_it() -> None:
    every = {one.date for one in examples_of(QUIET, set())}
    assert sorted(every) == DAYS[365:390]  # The first one needs a whole year before it.
    left = {one.date for one in examples_of(QUIET, {DAYS[378]})}
    assert sorted(every - left) == DAYS[368:389]


def test_without_volume_there_is_no_example() -> None:
    assert list(examples_of([(day, 10_000, 0) for day in DAYS], set())) == []


@pytest.fixture
def library(market: psycopg.Connection) -> psycopg.Connection:
    build(market)
    return market


def test_a_second_program_finds_the_same(library: psycopg.Connection) -> None:
    count, wrong = problems(library)
    assert count > 5_000
    assert wrong == []


def test_no_example_shows_a_day_of_a_level(library: psycopg.Connection) -> None:
    [(first, last)] = library.execute(
        "SELECT max(ended) FILTER (WHERE date < %(day)s), min(date) FILTER (WHERE date > %(day)s)"
        " FROM market.examples",
        {"day": date_of(15)},
    ).fetchall()
    assert first == date_of(0)
    assert last == date_of(41)


def test_again_gives_the_same_library(library: psycopg.Connection) -> None:
    every = "SELECT md5(string_agg(e::text, '' ORDER BY stock, date)) FROM market.examples AS e"
    before = library.execute(every).fetchall()
    assert build(library) > 0
    assert library.execute(every).fetchall() == before


def test_a_failed_job_keeps_the_old_library(library: psycopg.Connection) -> None:
    before = library.execute("SELECT count(*) FROM market.examples").fetchone()
    library.execute(
        "UPDATE market.price_history SET cents = 0 WHERE stock = 'MADE3E' AND date < %s",
        [date_of(-200)],
    )
    with pytest.raises(ZeroDivisionError):
        build(library)
    assert library.execute("SELECT count(*) FROM market.examples").fetchone() == before


def test_without_live_prices_it_says_so(market: psycopg.Connection) -> None:
    market.execute("UPDATE market.live SET version = NULL")
    with pytest.raises(LookupError):
        build(market)


def test_the_app_may_only_read(library: psycopg.Connection) -> None:
    library.execute('DROP ROLE IF EXISTS "app-1"')
    library.execute('CREATE ROLE "app-1"')
    let_read(library, "app-1")
    asked = "SELECT has_table_privilege('app-1', 'market.examples', %s)"
    rights = [library.execute(asked, [right]).fetchone()[0] for right in ("SELECT", "INSERT")]
    library.execute('DROP OWNED BY "app-1"')
    library.execute('DROP ROLE "app-1"')
    assert rights == [True, False]
