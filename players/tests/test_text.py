import re
from dataclasses import replace
from datetime import date

import pytest
from made_up import made_up_level, with_other_future
from stock_engine.game_round import GameRound
from stock_engine.play import Order, play_day
from stock_engine.portfolio import Portfolio

from stock_players import past, text
from stock_players.levels import SLOTS

LEVEL = made_up_level()


def portfolio(day: int) -> Portfolio:
    game = LEVEL.game()
    now = Portfolio.start(game)
    for number in range(1, day):
        orders = [Order("A", "buy", 3)] if number == 1 else []
        now = play_day(game, now, day=number, orders=orders).portfolio
    return now


@pytest.mark.parametrize("day", range(1, 30))
def test_the_text_never_knows_the_future(day: int) -> None:
    now = text.question(LEVEL, day, portfolio(day))
    assert text.question(with_other_future(LEVEL, day), day, portfolio(day)) == now
    # The test itself works: other prices of today do change the text.
    assert text.question(with_other_future(LEVEL, day - 1), day, portfolio(day)) != now


@pytest.mark.parametrize(
    "last_day", [date(2020, 1, 15), date(2024, 3, 29), date(2022, 7, 20), date(2021, 12, 31)]
)
def test_a_week_month_or_year_that_is_not_over_shows_no_later_price(last_day: date) -> None:
    """Day 1 to 29 cover every weekday, the end of months and of a year, and a leap day."""
    level = made_up_level(3, last_day)
    now = level.start()
    for day in range(1, 30):
        question = text.question(level, day, now)
        assert text.question(with_other_future(level, day), day, now) == question
        now = play_day(level.game(), now, day=day, orders=[]).portfolio


def test_the_older_prices_end_where_the_daily_prices_begin() -> None:
    """The last weekly price is from the day before the first daily one, and no day is twice."""
    lines = text.question(LEVEL, 1, portfolio(1)).splitlines()
    header = "A | B | C | D | E"
    monthly, weekly = (at for at, line in enumerate(lines) if line == header)
    older, daily = LEVEL.history.rows[:-60], lines[lines.index(f"day | {header}") + 1]
    written = [" | ".join(map(text.dollars, row)) for row in older]
    assert lines[lines.index("", weekly) - 1] == written[-1]
    assert daily == " | ".join(["-29", *map(text.dollars, LEVEL.history.rows[-60])])
    shown = (
        lines[monthly + 1 : lines.index("", monthly)] + lines[weekly + 1 : lines.index("", weekly)]
    )
    places = [written.index(line) for line in shown]
    assert places == sorted(set(places))


def test_the_changes_of_the_buttons_are_there() -> None:
    today, first = LEVEL.cents[1, "A"], LEVEL.history.rows[0][0]
    exact = (today - first) * 100 / first
    line = next(x for x in text.question(LEVEL, 1, portfolio(1)).splitlines() if "MAX" in x)
    assert line.startswith("A: 1W ")
    assert "5Y N/A" in line
    assert float(line.rsplit("MAX ")[1].rstrip("%")) == pytest.approx(exact, abs=0.006)


def test_the_place_between_low_and_high() -> None:
    def shown(low: int, high: int) -> str:
        clue = LEVEL.clues[1, "A"]._replace(low=low, high=high)
        level = replace(LEVEL, clues={**LEVEL.clues, (1, "A"): clue})
        return text.question(level, 1, portfolio(1))

    today = LEVEL.cents[1, "A"]
    assert "place 25%," in shown(today - 100, today + 300)
    assert "place flat," in shown(today, today)


def test_the_text_has_every_number_of_today() -> None:
    now = text.question(LEVEL, 2, portfolio(2))
    for slot in SLOTS:
        assert f"{LEVEL.cents[2, slot] / 100:.2f}" in now
        assert f"{LEVEL.cents[-29, slot] / 100:.2f}" in now
        assert f"{LEVEL.clues[2, slot].high / 100:.2f}" in now
    assert "Today is day 2 of 30." in now
    assert "A: 3 shares" in now
    assert f"Cash: ${(1_000_000 - 3 * LEVEL.cents[1, 'A']) / 100:.2f}" in now


def test_an_empty_clue_is_not_a_number() -> None:
    clues = {key: clue._replace(activity=None) for key, clue in LEVEL.clues.items()}
    level = replace(LEVEL, clues=clues)
    assert "activity N/A" in text.question(level, 1, portfolio(1))


def test_a_clue_is_written_with_its_exact_hundredths() -> None:
    assert [text.hundredths(n) for n in (-905, -5, 0, 7, 1234)] == [
        "-9.05",
        "-0.05",
        "0.00",
        "0.07",
        "12.34",
    ]


def test_there_is_no_date_and_no_level_number() -> None:
    whole = text.RULES + text.question(LEVEL, 29, portfolio(29))
    assert not re.search(r"\b(19|20)\d\d\b", whole)
    assert "level" not in whole.lower()


def test_the_version_covers_the_text_for_shares(monkeypatch: pytest.MonkeyPatch) -> None:
    before = text.version()
    real = text.question
    monkeypatch.setattr(text, "question", lambda *a: real(*a).replace("shares, worth", "x"))
    assert text.version() != before


@pytest.mark.parametrize("name", past.MONTHS)
def test_the_version_covers_how_every_change_is_calculated(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    before = text.version()
    monkeypatch.setitem(past.MONTHS, name, past.MONTHS[name] + 12)
    assert text.version() != before


def test_the_text_says_what_a_player_needs() -> None:
    for words in (
        "days 1 through 29",
        "are a tie",
        "positive whole",
        "without the minus signs",
        "digits only",
        "cut off",
        "may be incomplete",
        "including prices that you don't see",
        "MAX starts at the earliest daily price",
        "rounded to the nearest whole percent",
    ):
        assert words in text.RULES.replace(" \n", " ")


def test_day_30_and_a_wrong_portfolio_are_refused() -> None:
    with pytest.raises(ValueError, match="day"):
        text.question(LEVEL, 30, portfolio(29))
    with pytest.raises(ValueError, match="day"):
        text.question(LEVEL, 5, portfolio(4))


def test_the_version_changes_with_every_part_of_the_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = text.version()
    assert re.fullmatch("[0-9a-f]{12}", before)
    monkeypatch.setattr(text, "RULES", text.RULES + " ")
    assert text.version() != before


def test_the_numbers_in_the_rules_are_the_numbers_of_the_engine() -> None:
    game = LEVEL.game()
    assert isinstance(game, GameRound)
    assert f"${game.start_cash / 100:,.0f}" in text.RULES
    assert f"{game.days} trading days" in text.RULES
    assert f"days 1 through {game.days - 1}" in text.RULES
