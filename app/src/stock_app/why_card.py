"""Why was the answer wrong: the ten questions with a card. Only numbers that the card has too."""

from collections.abc import Callable, Mapping

from stock_app.cards import Card, Kind
from stock_app.patterns import FAR
from stock_app.why_parts import Number, WhyWrong
from stock_app.why_tips import CARD_TIPS
from stock_app.words import dollars, percent

# What the two stocks are called.
Names = tuple[str, str]
Parts = tuple[list[Number], list[str], str]


def why_card(card: Card, given: str, names: Mapping[str, str]) -> WhyWrong:
    both = (names[card.answer], names[given])
    numbers, because, own = PARTS[card.kind](card, given, both)
    question = card.words.question.replace("**", "").replace("{company}", card.company or "")
    return WhyWrong(question, *both, numbers, because, own, CARD_TIPS[card.kind])


def _price(key: str, cents: int, says: str, must: bool = False) -> Number:
    return Number(key, dollars(cents), says, 0, must)


def _move(key: str, tenths: int, name: str, time: str, must: bool = True) -> Number:
    way = 1 if tenths > 0 else -1
    says = f"how much {name} {_verb(tenths)} {time}"
    return Number(key, percent(tenths), says, way if tenths else 0, must)


def _verb(number: int) -> str:
    return "rose" if number > 0 else "fell" if number < 0 else "stayed the same"


def _went(number: int, key: str) -> str:
    return f"{_verb(number)} {key}" if number else "did not change"


def _chart(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    (first, second, third), other = card.cells[card.answer], card.cells[given]
    ways = [second - first, third - second], [other[1] - other[0], other[2] - other[1]]
    form, wrong = (f"{_verb(one)} and then {_verb(two)}" for one, two in ways)
    times = ("3 months ago", "1 month ago", "today")
    numbers = [
        _price(f"{key}{at}", cents, f"the price of {name} {time}")
        for key, name, row in (("A", right, (first, second, third)), ("B", mine, other))
        for at, (cents, time) in enumerate(zip(row, times, strict=True), 1)
    ]
    because = [f"The chart {form}. {right} did the same.", f"{mine} {wrong}."]
    own = (
        f"The chart {form}. {right} did the same: from {{A1}} it {_verb(ways[0][0])} to {{A2}},"
        f" then it {_verb(ways[0][1])} to {{A3}}. {mine} {wrong}."
    )
    return numbers, because, own


def _return(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    (_, gain, best), (_, other, less) = card.cells[card.answer], card.cells[given]
    numbers = [
        Number(key, f"${1_000 + tenths:,}", f"what $1,000 in {name} became in a month", 0, True)
        for key, name, tenths in (("A1", right, best), ("B1", mine, less))
    ]
    because = [f"The same money grew the most in {right}."]
    own = f"$1,000 in {right} became {{A1}}, more than in any other stock. $1,000 in {mine} became"
    own += " {B1}."
    if other > gain:
        trap = f"One share of {mine} made more dollars, but it costs a lot more too."
        because.append(trap)
        own += f" {trap}"
    return numbers, because, own


def _surprise(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    numbers, said = [], []
    for key, name, slot in (("A", right, card.answer), ("B", mine, given)):
        today, usual = card.cells[slot]
        if today:
            numbers.append(_move(f"{key}1", today, name, "today"))
        says = f"how much {name} moves on a usual day"
        numbers.append(Number(f"{key}2", percent(usual), says, 0, True))
        only = "only " if key == "A" else ""
        went = _went(today, f"{{{key}1}}")
        said.append(f"{name} {went} today, and on a usual day it moves {only}{{{key}2}}.")
    because = [
        f"For {right} the move of today was much bigger than usual.",
        f"For {mine} it was not such a surprise.",
    ]
    return numbers, because, f"{' '.join(said)} So the surprise was {right}."


def _turn(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    (month, week), (other_month, other_week) = card.cells[card.answer], card.cells[given]
    good_month = month > 0
    kind = "good" if good_month else "bad"
    same = (other_month > 0) == good_month
    numbers = [
        _move("A1", month, right, "in the last month", must=not same),
        _move("A2", week, right, "in the last week", must=same),
        _move("B1", other_month, mine, "in the last month", must=not same),
        _move("B2", other_week, mine, "in the last week", must=same),
    ]
    first = f"{right} had a {kind} month, and then it {_verb(week)} in the last week."
    own = (
        f"{right} {_verb(month)} {{A1}} in the last month, but {_verb(week)} {{A2}} in the last"
        " week."
    )
    if same:
        because = [first, f"{mine} had a {kind} month too, but it also {_verb(other_week)}."]
        own += f" {mine} had a {kind} month too, but it also {_verb(other_week)} in the last week,"
        own += " by {B2}."
    else:
        other = "bad" if good_month else "good"
        because = [first, f"{mine} had a {other} month."]
        own += f" {mine} does not fit, because it had a {other} month: it {_verb(other_month)}"
        own += " {B1}."
    return numbers, because, own


def _trend(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    times = ("1 year ago", "1 month ago", "1 week ago")
    *_, now = card.cells[card.answer]
    *before, mine_now = card.cells[given]
    # The nearest day on which it did not cost less than today
    found = zip(reversed(before), reversed(times), strict=True)
    old, time = next((cents, time) for cents, time in found if cents >= mine_now)
    numbers = [
        _price("A1", now, f"the price of {right} today", True),
        _price("B1", mine_now, f"the price of {mine} today", True),
        _price("B2", old, f"the price of {mine} {time}", True),
    ]
    because = [
        f"{right} cost more than 1 week, 1 month and 1 year ago.",
        f"{mine} did not cost more than {time}.",
    ]
    own = f"{right} cost {{A1}}, more than 1 week, 1 month and 1 year ago. {mine} cost {{B1}}, but"
    return numbers, because, f"{own} {time} it was {{B2}}."


def _weight(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    (_, price, most), (_, other_price, less) = card.cells[card.answer], card.cells[given]
    numbers = [
        _price("A1", most, f"your money in {right}", True),
        _price("B1", less, f"your money in {mine}", True),
    ]
    because = [f"You had the most money in {right}. You had less money in {mine}."]
    own = (
        f"You had {{A1}} in {right} and only {{B1}} in {mine}. 10% of more money is more, so with"
        f" {right} you would lose the most."
    )
    if other_price > price:
        trap = f"One share of {mine} costs more, but that does not count here."
        because.append(trap)
        own += f" {trap}"
    return numbers, because, own


def _low(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    (low, now, week), (other_low, other_now, other_week) = (
        card.cells[slot] for slot in (card.answer, given)
    )
    far = other_now >= FAR * other_low
    numbers = [
        _price("A1", now, f"the price of {right} today", far),
        _price("A2", low, f"the lowest price of {right} in 12 months", far),
        _move("A3", week, right, "in the last week", must=not far),
        _price("B1", other_now, f"the price of {mine} today", far),
        _price("B2", other_low, f"the lowest price of {mine} in 12 months", far),
    ]
    because = [f"{right} was almost at its lowest price, and it rose in the last week."]
    own = f"{right} cost {{A1}}, almost its lowest price of {{A2}}, and it rose {{A3}} in the last"
    if far:
        because.append(f"{mine} was far above its lowest price.")
        own += f" week. {mine} cost {{B1}}, far above its lowest price of {{B2}}."
    else:
        numbers.append(_move("B3", other_week, mine, "in the last week"))
        because.append(f"{mine} was almost at its lowest price too, but it fell in the last week.")
        own += f" week. {mine} was almost at its lowest price too, but it fell {{B3}} in the last"
        own += " week."
    return numbers, because, own


def _business(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    because = [
        f"{right} and {card.company} are in the same industry.",
        f"{mine} is in another industry.",
    ]
    own = (
        f"{right} and {card.company} are in the same industry, so the same bad news can hit both."
        f" {mine} is in another industry."
    )
    return [], because, own


def _steps(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    (steps, week, now), (other, other_week, other_now) = (
        card.cells[slot] for slot in (card.answer, given)
    )
    ups, other_ups = (sum(one > 0 for one in row) for row in (steps, other))
    many = 2 * other_ups > len(other)
    count = "on how many of the last 5 days {} went up"
    numbers = [
        Number("A1", str(ups), count.format(right), 0, not many),
        _price("A2", now, f"the price of {right} today", many),
        _price("A3", week, f"the price of {right} 1 week ago", many),
        Number("B1", str(other_ups), count.format(mine), 0, not many),
    ]
    because = [f"{right} went up on most of the days, but it cost less than 1 week ago."]
    own = (
        f"{right} went up on {{A1}} of the last 5 days, but it cost {{A2}} today and {{A3}} 1 week"
        f" ago. {mine} went up on"
    )
    if not many:
        because.append(f"{mine} did not go up on most of the days.")
        return numbers, because, f"{own} only {{B1}} of the 5 days."
    numbers += [
        _price("B2", other_now, f"the price of {mine} today", True),
        _price("B3", other_week, f"the price of {mine} 1 week ago", True),
    ]
    less = "more today than" if other_now > other_week else "the same as"
    because.append(f"{mine} went up on many days too, but it cost {less} 1 week ago.")
    return numbers, because, f"{own} {{B1}} days, but it cost {less} 1 week ago: {{B2}} and {{B3}}."


PARTS: dict[Kind, Callable[[Card, str, Names], Parts]] = {
    "price chart": _chart,
    "percent return": _return,
    "volatility": _surprise,
    "bounce": _turn,
    "pullback": _turn,
    "uptrend": _trend,
    "concentration": _weight,
    "52-week low": _low,
    "diversification": _business,
    "weekly return": _steps,
}
