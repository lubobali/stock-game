"""The ten questions of the Joker. A second program reads only the card, like a player."""

import random
from collections import Counter

import pytest
from solver import read_card

from stock_app.card_page import show_card
from stock_app.cards import WORDS, Card
from stock_app.past import Chart, Past
from stock_app.patterns import possible

SLOTS = "ABCDE"


def past(now: int = 10_000, **changes: object) -> Past:
    """A stock that costs $100 and never moved."""
    flat = Past(
        stock="?",
        now=now,
        week=now,
        month=now,
        quarter=now,
        year=now,
        low=now // 2,
        last=(now,) * 6,
        calm=10,
        chart=Chart((now // 2, now), (0, 0, 1)),
    )
    return flat._replace(**changes)


def five(**some: Past) -> dict[str, Past]:
    return {slot: some.get(slot, past()) for slot in SLOTS}


def cards(kind: str, stocks: dict[str, Past], mine: dict[str, int] | None = None) -> list[Card]:
    return [card for card in possible(stocks, mine or {}, {}) if card.kind == kind]


def answers(kind: str, stocks: dict[str, Past], mine: dict[str, int] | None = None) -> list[str]:
    return [card.answer for card in cards(kind, stocks, mine)]


def test_percent_return() -> None:
    """A won $10 of $100, that is 10%. B won $20 of $1,000, that is only 2%."""
    stocks = five(A=past(11_000, month=10_000), B=past(102_000, month=100_000))
    [card] = cards("percent return", stocks)
    assert (card.answer, card.trap) == ("A", True)
    assert card.cells["B"] == (102_000, 2_000, 20)
    # Now A also won the most dollars. That is allowed, but another question is better.
    [card] = cards("percent return", stocks | {"B": past(100_900, month=100_000)})
    assert (card.answer, card.trap) == ("A", False)


def test_percent_return_needs_a_clear_winner() -> None:
    near = five(A=past(11_000, month=10_000), B=past(10_710, month=10_000))
    assert answers("percent return", near) == []  # 10% and 7.1%
    clear = five(A=past(11_000, month=10_000), B=past(10_700, month=10_000))
    assert answers("percent return", clear) == ["A"]
    fell = {slot: past(9_000 - 1_000 * n, month=10_000) for n, slot in enumerate(SLOTS)}
    assert answers("percent return", fell) == []  # Nobody "made" money.


def day(now: int, before: int, calm: int) -> Past:
    return past(now, last=(before,) * 5 + (now,), calm=calm)


def test_volatility() -> None:
    """A moved 4% and usually 1%. B moved 5%, but it usually moves 4%."""
    stocks = five(A=day(10_400, 10_000, 10), B=day(9_500, 10_000, 40))
    [card] = cards("volatility", stocks)
    assert (card.answer, card.trap) == ("A", True)
    assert card.cells["B"] == (-50, 40)
    assert answers("volatility", five(A=day(10_170, 10_000, 10))) == []  # Only 1.7 times.
    two = five(A=day(10_400, 10_000, 10), B=day(10_360, 10_000, 10))
    assert answers("volatility", two) == []  # 4 times and 3.6 times: not clear.
    # A moved 1% more than usual, and that is twice as much. B moved 2% more than usual: 1.4 times.
    other = five(A=day(10_200, 10_000, 10), B=day(10_700, 10_000, 50))
    assert answers("volatility", other) == []  # Both could be the biggest surprise.


def moved(month: int, week: int) -> Past:
    """It costs $100 now. The two changes are in dollars."""
    return past(month=10_000 - 100 * month, week=10_000 - 100 * week)


def test_bounce_and_pullback() -> None:
    """Two stocks fit the first half, so one number is not enough."""
    stocks = {
        "A": moved(-8, 3),
        "B": moved(-9, -2),
        "C": moved(6, 2),
        "D": moved(5, -4),
        "E": moved(7, 3),
    }
    assert answers("bounce", stocks) == ["A"]
    assert answers("pullback", stocks) == ["D"]
    assert answers("bounce", stocks | {"B": moved(9, 2)}) == []  # Only A had a bad month.
    assert answers("bounce", stocks | {"B": moved(-9, 2)}) == []  # Two right answers.
    almost = moved(5, 0)._replace(week=9_980)  # +0.2% looks like nothing.
    assert answers("bounce", stocks | {"E": almost}) == []


def test_uptrend() -> None:
    up = past(12_000, week=11_900, month=11_000, year=9_000)
    dear = past(90_000, week=90_000, month=80_000, year=70_000)
    [card] = cards("uptrend", five(A=up, B=dear))
    assert (card.answer, card.trap) == ("A", True)  # B costs the most, but not more than last week.
    assert card.cells["A"] == (9_000, 11_000, 11_900, 12_000)
    assert answers("uptrend", five(A=up, B=dear._replace(week=89_999))) == []


def test_concentration() -> None:
    stocks = five(A=past(1_000), B=past(50_000), C=past(20_000))
    [card] = cards("concentration", stocks, {"A": 400, "B": 2, "C": 5})
    assert (card.answer, card.trap) == ("A", True)  # $4,000, $1,000 and $1,000
    assert card.cells == {
        "A": (400, 1_000, 400_000),
        "B": (2, 50_000, 100_000),
        "C": (5, 20_000, 100_000),
    }
    assert cards("concentration", stocks, {"A": 400, "B": 2}) == []  # Only two stocks
    assert cards("concentration", stocks, {"A": 400, "B": 7, "C": 5}) == []  # $4,000 and $3,500


def test_52_week_low() -> None:
    """A and B are close to the low. Only A went up."""
    stocks = five(
        A=past(10_300, low=10_000, week=10_000),
        B=past(10_300, low=10_000, week=10_600),
        C=past(20_000, low=10_000, week=15_000),
    )
    assert answers("52-week low", stocks) == ["A"]
    alone = stocks | {"B": past(20_000, low=10_000)}
    assert [card.trap for card in cards("52-week low", alone)] == [False]
    unclear = stocks | {"C": past(10_800, low=10_000, week=10_000)}
    assert answers("52-week low", unclear) == []  # 8% above: is that "almost"?


def test_weekly_return() -> None:
    """A: 4 small steps up and 1 big fall."""
    a = past(9_500, week=10_000, last=(10_000, 10_100, 10_200, 10_300, 9_400, 9_500))
    b = past(10_500, week=10_000, last=(10_000, 10_100, 10_200, 10_300, 10_400, 10_500))
    c = past(9_500, week=10_000, last=(10_000, 9_900, 9_800, 9_700, 9_600, 9_500))
    stocks = {"A": a, "B": b, "C": c, "D": b, "E": b}
    [card] = cards("weekly return", stocks)
    assert card.answer == "A"
    assert card.cells["A"] == ((1, 1, 1, -1, 1), 10_000, 9_500)
    still = b._replace(last=(10_000, 10_000, 10_200, 10_300, 10_400, 10_500))
    assert cards("weekly return", stocks | {"E": still}) == []  # There is no arrow for 0.


def test_price_chart() -> None:
    chart = Chart((8_000, 12_000, 9_000), (0, 1, 2))
    a = past(9_000, quarter=8_000, month=12_000, chart=chart)
    b = past(9_000, quarter=12_000, month=8_000, chart=Chart((12_000, 8_000, 9_000), (0, 1, 2)))
    [one, two] = cards("price chart", five(A=a, B=b))
    assert (one.answer, two.answer) == ("A", "B")
    assert one.chart == chart
    assert one.cells["B"] == (12_000, 8_000, 9_000)
    assert answers("price chart", five(A=a, B=a)) == []
    close = a._replace(chart=Chart((1_000, 90_000), (0, 0, 1)))  # The dots are at one height.
    assert answers("price chart", five(A=close)) == []


def test_diversification() -> None:
    shown = dict(zip(SLOTS, ("DAL", "JPM", "LLY", "NVDA", "XOM"), strict=True))
    stocks = {slot: past(stock=stock) for slot, stock in shown.items()}
    names = {"UAL": "United Airlines", "AAL": "American Airlines", "C": "Citigroup"}
    found = [card for card in possible(stocks, {}, names) if card.kind == "diversification"]
    assert [(card.answer, card.about) for card in found] == [
        ("A", "AAL"),
        ("A", "UAL"),
        ("B", "C"),
    ]
    assert "**United Airlines**" in found[1].words.question
    assert not found[0].words.columns


@pytest.mark.parametrize("gone", ["week", "month", "quarter", "year", "low", "chart"])
def test_a_missing_number_is_never_on_a_card(gone: str) -> None:
    dice = random.Random(4)
    for _ in range(500):
        stocks = _made_up(dice)
        stocks["C"] = stocks["C"]._replace(**{gone: None})
        for card in possible(stocks, {}, {}):
            assert None not in card.cells["C"]


def _made_up(dice: random.Random) -> dict[str, Past]:
    """Prices with few possible steps, so equal numbers come often."""
    stocks = {}
    for slot in SLOTS:
        base = dice.choice((2_000, 10_000, 40_000))
        prices = [base * dice.randrange(88, 113) // 100 for _ in range(9)]
        last = tuple(base * dice.randrange(97, 104) // 100 for _ in range(6))
        now, week = last[-1], last[0]
        month, quarter, year = prices[:3]
        line = (quarter, prices[3], month, prices[4], now)
        stocks[slot] = Past(
            stock="?",
            now=now,
            week=week,
            month=month,
            quarter=quarter,
            year=year,
            low=min(*line, *last) * dice.choice((100, 97, 80)) // 100,
            last=last,
            calm=dice.randrange(3, 30),
            chart=Chart(line, (0, 2, 4)),
        )
    return stocks


def test_a_second_program_finds_every_answer_on_the_card() -> None:
    dice = random.Random(11)
    seen: Counter[str] = Counter()
    for _ in range(20_000):
        stocks = _made_up(dice)
        mine = {slot: dice.randrange(1, 90) for slot in SLOTS if dice.random() < 0.7}
        for card in possible(stocks, mine, {}):
            seen[card.kind] += 1
            assert read_card(show_card(card).model_dump()) == [card.answer], card
    assert set(seen) == set(WORDS) - {"diversification"}  # These companies have no business.
    assert min(seen.values()) > 100, seen


def test_the_place_in_the_list_says_nothing_about_the_answer() -> None:
    dice = random.Random(6)
    found = Counter(card.answer for _ in range(8_000) for card in possible(_made_up(dice), {}, {}))
    assert max(found.values()) < 1.1 * min(found.values())


def test_the_words_of_the_card() -> None:
    """No "I", no advice, and no hint names a column."""
    for name, question, hint, columns in WORDS.values():
        assert name
        assert question.endswith("?")
        assert question.count("**") % 2 == 0
        words = f" {question} {hint} ".lower()
        for bad in (" i ", " who ", "should", "will win", "vector"):
            assert bad not in words
        for column in columns:
            assert column.title.lower() not in hint.lower().split(". ")


def test_the_words_after_the_answer_never_say_the_opposite() -> None:
    """A fall of 0.04% is "0.0%", and then the Joker would say "did not change"."""
    fell = past(100_000, week=100_100, last=(100_100, 99_900, 99_930, 99_960, 99_980, 100_000))
    rest = {
        slot: past(9_500, last=(10_000, 9_900, 9_800, 9_700, 9_600, 9_500), week=10_000)
        for slot in "BCDE"
    }
    assert answers("weekly return", {"A": fell} | rest) == ["A"]
    tiny = fell._replace(week=100_040, last=(100_040, *fell.last[1:]))
    assert answers("weekly return", {"A": tiny} | rest) == []
    climbs = past(100_000, week=99_000, month=99_000, year=99_000)
    assert answers("uptrend", five(A=climbs)) == ["A"]
    assert answers("uptrend", five(A=climbs._replace(month=99_960))) == []
