"""The ten questions of the Joker: which of them are fair today, and what is the answer?

The app does all the math, and the answer is judged by exactly the numbers on the card. There is
always one right answer, and it is clearly ahead. No question says which stock will win.
"""

from collections.abc import Mapping
from fractions import Fraction
from itertools import pairwise

from stock_app.business import alike
from stock_app.cards import WORDS, Card, Cell, Kind
from stock_app.facts import percent
from stock_app.past import Past

Stocks = Mapping[str, Past]
Shares = Mapping[str, int]
Cells = dict[str, tuple[Cell, ...]]

# In tenths of a percent. With a smaller change nobody sees if it was a good or a bad week.
CLEAR = 3
# So much better than the second one is the best stock of the month.
AHEAD = 30
# A surprise is so many times a usual day, and so many usual days more than the second one.
SURPRISE, MORE = Fraction(18, 10), Fraction(1, 2)
# "Almost at the lowest price" is at most the first one above it. Between the two nobody knows.
ALMOST, FAR = Fraction(106, 100), Fraction(110, 100)
# The most money in one stock, compared with the second one.
HEAVY = Fraction(12, 10)
OWN_STOCKS = 3
# The dots on the chart must be so far apart, as a part of its height.
APART = Fraction(12, 100)


def possible(stocks: Stocks, mine: Shares, names: Mapping[str, str]) -> list[Card]:
    """All fair questions about these stocks. `mine` are the player's shares.

    `names` are the names of the other companies of the game, by stock.
    """
    cards = [
        *_price_chart(stocks),
        _percent_return(stocks),
        _volatility(stocks),
        _turned(stocks, "bounce", -1),
        _turned(stocks, "pullback", 1),
        _uptrend(stocks),
        _concentration(stocks, mine),
        _year_low(stocks),
        _weekly_return(stocks),
        *_diversification(stocks, names),
    ]
    return [card for card in cards if card]


def _card(kind: Kind, cells: Cells, answer: str | None, trap: bool = True) -> Card | None:
    return Card(kind, WORDS[kind], cells, answer, trap) if answer else None


def _only(fits: Mapping[str, bool]) -> str | None:
    found = [slot for slot, yes in fits.items() if yes]
    return found[0] if len(found) == 1 else None


def _ahead(numbers: Mapping[str, int | Fraction]) -> tuple[str, int | Fraction, int | Fraction]:
    """The stock with the highest number, this number, and the next one."""
    first, second = sorted(numbers, key=numbers.__getitem__, reverse=True)[:2]
    return first, numbers[first], numbers[second]


def _is_highest(answer: str, numbers: Mapping[str, int]) -> bool:
    return numbers[answer] == max(numbers.values())


def _has(stocks: Stocks, *names: str) -> bool:
    return all(getattr(one, name) is not None for one in stocks.values() for name in names)


def _sign(number: int) -> int:
    return (number > 0) - (number < 0)


def _price_chart(stocks: Stocks) -> list[Card]:
    if not _has(stocks, "quarter", "month", "chart"):
        return []
    cells = {slot: (one.quarter, one.month, one.now) for slot, one in stocks.items()}
    ways = {slot: (_sign(b - a), _sign(c - b)) for slot, (a, b, c) in cells.items()}
    cards = []
    for slot, (first, second, third) in cells.items():
        chart = stocks[slot].chart
        least = APART * (max(chart.prices) - min(chart.prices))
        clear = min(abs(second - first), abs(third - second)) > least
        if clear and [*ways.values()].count(ways[slot]) == 1:
            cards.append(Card("price chart", WORDS["price chart"], cells, slot, chart=chart))
    return cards


def _percent_return(stocks: Stocks) -> Card | None:
    if not _has(stocks, "month"):
        return None
    cells = {
        slot: (one.now, one.now - one.month, percent(one.month, one.now))
        for slot, one in stocks.items()
    }
    answer, best, second = _ahead({slot: row[2] for slot, row in cells.items()})
    if best <= 0 or best - second < AHEAD:
        return None
    trap = not _is_highest(answer, {slot: row[1] for slot, row in cells.items()})
    return _card("percent return", cells, answer, trap)


def _volatility(stocks: Stocks) -> Card | None:
    cells = {slot: (percent(one.last[-2], one.now), one.calm) for slot, one in stocks.items()}
    if any(calm <= 0 for _, calm in cells.values()):
        return None
    times = {slot: Fraction(abs(today), calm) for slot, (today, calm) in cells.items()}
    answer, best, second = _ahead(times)
    if best < SURPRISE or best - second < MORE:
        return None
    # A player may also count the points above the usual move. Both ways must find the same stock.
    points = {slot: abs(today) - calm for slot, (today, calm) in cells.items()}
    if _only({slot: more == max(points.values()) for slot, more in points.items()}) != answer:
        return None
    trap = not _is_highest(answer, {slot: abs(today) for slot, (today, _) in cells.items()})
    return _card("volatility", cells, answer, trap)


def _turned(stocks: Stocks, kind: Kind, way: int) -> Card | None:
    """The month went this way, and the last week the other way.

    Two stocks or more had such a month, so the player must read both numbers.
    """
    if not _has(stocks, "week", "month"):
        return None
    cells = {
        slot: (percent(one.month, one.now), percent(one.week, one.now))
        for slot, one in stocks.items()
    }
    if any(abs(number) < CLEAR for row in cells.values() for number in row):
        return None
    if sum(month * way > 0 for month, _ in cells.values()) < 2:
        return None
    fits = {slot: month * way > 0 > week * way for slot, (month, week) in cells.items()}
    return _card(kind, cells, _only(fits))


def _uptrend(stocks: Stocks) -> Card | None:
    if not _has(stocks, "week", "month", "year"):
        return None
    cells = {slot: (one.year, one.month, one.week, one.now) for slot, one in stocks.items()}
    answer = _only({slot: now > max(before) for slot, (*before, now) in cells.items()})
    if answer and not all(percent(before, cells[answer][-1]) for before in cells[answer][:-1]):
        return None  # The words after the answer would say "did not change".
    trap = bool(answer) and not _is_highest(answer, {s: one.now for s, one in stocks.items()})
    return _card("uptrend", cells, answer, trap)


def _concentration(stocks: Stocks, mine: Shares) -> Card | None:
    cells = {
        slot: (mine[slot], one.now, mine[slot] * one.now)
        for slot, one in stocks.items()
        if mine.get(slot, 0) > 0
    }
    if len(cells) < OWN_STOCKS:
        return None
    answer, most, second = _ahead({slot: row[2] for slot, row in cells.items()})
    if most < HEAVY * second:
        return None
    trap = not _is_highest(answer, {slot: row[1] for slot, row in cells.items()})
    return _card("concentration", cells, answer, trap)


def _year_low(stocks: Stocks) -> Card | None:
    if not _has(stocks, "week", "low"):
        return None
    cells = {slot: (one.low, one.now, percent(one.week, one.now)) for slot, one in stocks.items()}
    if any(ALMOST * low < now < FAR * low for low, now, _ in cells.values()):
        return None
    near = {slot: week for slot, (low, now, week) in cells.items() if now <= ALMOST * low}
    if any(abs(week) < CLEAR for week in near.values()):
        return None
    answer = _only({slot: week > 0 for slot, week in near.items()})
    return _card("52-week low", cells, answer, trap=len(near) > 1)


def _weekly_return(stocks: Stocks) -> Card | None:
    if not _has(stocks, "week"):
        return None
    moves = {slot: tuple(b - a for a, b in pairwise(one.last)) for slot, one in stocks.items()}
    steps = {slot: tuple(map(_sign, row)) for slot, row in moves.items()}
    if any(0 in row for row in moves.values()):  # There is no arrow for it.
        return None
    cells = {slot: (steps[slot], one.week, one.now) for slot, one in stocks.items()}
    most = {slot: sum(row) > 0 for slot, row in steps.items()}
    answer = _only({slot: most[slot] and one.now < one.week for slot, one in stocks.items()})
    if answer and not percent(stocks[answer].week, stocks[answer].now):
        return None  # The words after the answer would say "did not change".
    card = _card("weekly return", cells, answer, trap=sum(most.values()) > 1)
    return card and card._replace(moves=moves)


def _diversification(stocks: Stocks, names: Mapping[str, str]) -> list[Card]:
    slots = {one.stock: slot for slot, one in stocks.items()}
    words = WORDS["diversification"]
    return [
        Card(
            "diversification",
            words._replace(question=words.question.format(company=names[other])),
            dict.fromkeys(stocks, ()),
            slots[stock],
            about=other,
            company=names[other],
        )
        for stock, others in alike(list(slots)).items()
        for other in others
        if other in names
    ]
