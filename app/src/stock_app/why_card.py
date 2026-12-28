"""Why was the answer wrong: the ten questions with a card. Only numbers that the card has too."""

from collections.abc import Callable, Mapping

from stock_app.cards import Card, Kind
from stock_app.patterns import FAR
from stock_app.why_parts import Fact, WhyWrong
from stock_app.why_tips import CARD_TIPS
from stock_app.words import dollars, percent

# What the two stocks are called: the right one and the player's.
Names = tuple[str, str]
Parts = tuple[list[Fact], list[str], str]


def why_card(card: Card, given: str, names: Mapping[str, str]) -> WhyWrong:
    both = (names[card.answer], names[given])
    facts, because, own = PARTS[card.kind](card, given, both)
    others = (card.company,) if card.company else ()
    question = card.words.question.replace("**", "").replace("{company}", card.company or "")
    return WhyWrong(question, *both, facts, because, own, CARD_TIPS[card.kind], others)


def _verb(number: int) -> str:
    return "rose" if number > 0 else "fell" if number < 0 else "stayed the same"


def _move(key: str, tenths: int, time: str, must: bool = True) -> Fact:
    if tenths == 0:
        return Fact(key, f"did not change {time}", (), must)
    return Fact(key, f"{_verb(tenths)} {{}} {time}", (percent(tenths),), must)


def _chart(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    facts, forms = [], []
    for key, slot in (("A1", card.answer), ("B1", given)):
        first, second, third = card.cells[slot]
        one, two = _verb(second - first), _verb(third - second)
        forms.append(f"{one} and then {two}")
        prices = tuple(map(dollars, (first, second, third)))
        facts.append(Fact(key, f"{one} from {{}} to {{}} and then {two} to {{}}", prices, True))
    form, wrong = forms
    because = [f"The chart {form}. {right} did the same.", f"{mine} {wrong}."]
    own = f"The chart {form}. {right} did the same: it {{A1}}. But {mine} {{B1}}."
    return facts, because, own


def _return(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    (_, gain, best), (_, other, less) = card.cells[card.answer], card.cells[given]
    facts = [
        Fact(key, "turned $1,000 into {}", (f"${1_000 + tenths:,}",), True)
        for key, tenths in (("A1", best), ("B1", less))
    ]
    grew = {"rose": "grew too, but less", "fell": "lost money"}.get(_verb(less), "did not change")
    because = [f"{right} grew the most in a month.", f"{mine} {grew}."]
    own = f"In a month, {right} {{A1}}, more than any other stock. {mine} {{B1}}."
    if other > gain:
        trap = f"One share of {mine} made more dollars, but it costs a lot more too."
        because.append(trap)
        own += f" {trap}"
    return facts, because, own


def _surprise(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    facts = []
    for key, slot in (("A", card.answer), ("B", given)):
        today, usual = card.cells[slot]
        facts.append(_move(f"{key}1", today, "today"))
        only = "only " if key == "A" else ""
        facts.append(Fact(f"{key}2", f"moves {only}{{}} on a usual day", (percent(usual),), True))
    because = [
        f"For {right} the move of today was much bigger than usual.",
        f"For {mine} it was not such a surprise.",
    ]
    own = (
        f"{right} {{A1}}, and it {{A2}}. {mine} {{B1}}, and it {{B2}}. So the surprise was {right}."
    )
    return facts, because, own


def _turn(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    (month, week), (other_month, other_week) = card.cells[card.answer], card.cells[given]
    kind, other = ("good", "bad") if month > 0 else ("bad", "good")
    same = (other_month > 0) == (month > 0)
    facts = [
        _move("A1", month, "in the last month", must=not same),
        _move("A2", week, "in the last week", must=same),
        _move("B1", other_month, "in the last month", must=not same),
        _move("B2", other_week, "in the last week", must=same),
    ]
    because = [f"{right} had a {kind} month, and then it {_verb(week)} in the last week."]
    own = f"{right} {{A1}}, but it {{A2}}."
    if same:
        because.append(f"{mine} had a {kind} month too, but then it also {_verb(other_week)}.")
        return facts, because, f"{own} {mine} had a {kind} month too, but then it also {{B2}}."
    because.append(f"{mine} had a {other} month.")
    return facts, because, f"{own} {mine} does not fit, because it had a {other} month: it {{B1}}."


def _trend(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    times = ("1 year ago", "1 month ago", "1 week ago")
    *_, now = card.cells[card.answer]
    *before, mine_now = card.cells[given]
    # The nearest day on which it did not cost less than today
    found = zip(reversed(before), reversed(times), strict=True)
    old, time = next((cents, time) for cents, time in found if cents >= mine_now)
    more = "cost {} today, more than 1 week, 1 month and 1 year ago"
    facts = [
        Fact("A1", more, (dollars(now),), True),
        Fact(
            "B1",
            f"cost {{}} today, but {time} it was {{}}",
            (dollars(mine_now), dollars(old)),
            True,
        ),
    ]
    because = [
        f"{right} cost more than 1 week, 1 month and 1 year ago.",
        f"{mine} did not cost more than {time}.",
    ]
    return facts, because, f"{right} {{A1}}. {mine} {{B1}}."


def _weight(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    (_, price, most), (_, other_price, less) = card.cells[card.answer], card.cells[given]
    facts = [
        Fact("A1", "had {} of your money", (dollars(most),), True),
        Fact("B1", "had only {} of your money", (dollars(less),), True),
    ]
    because = [f"You had the most money in {right}, and less in {mine}."]
    own = (
        f"{right} {{A1}}, and {mine} {{B1}}. 10% of more money is more, so with {right} you would"
        " lose the most."
    )
    if other_price > price:
        trap = f"One share of {mine} costs more, but that does not count here."
        because.append(trap)
        own += f" {trap}"
    return facts, because, own


def _low(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    (low, now, week), (other_low, other_now, other_week) = (
        card.cells[slot] for slot in (card.answer, given)
    )
    far = other_now >= FAR * other_low
    near = "cost {} today, almost its lowest price of {}"
    facts = [
        Fact("A1", near, (dollars(now), dollars(low)), far),
        _move("A2", week, "in the last week", must=not far),
    ]
    because = [f"{right} was almost at its lowest price, and it rose in the last week."]
    own = f"{right} {{A1}}, and it {{A2}}."
    prices = (dollars(other_now), dollars(other_low))
    if far:
        facts.append(Fact("B1", "cost {} today, far above its lowest price of {}", prices, True))
        because.append(f"{mine} was far above its lowest price.")
        return facts, because, f"{own} But {mine} {{B1}}."
    facts += [Fact("B1", near, prices), _move("B2", other_week, "in the last week")]
    because.append(f"{mine} was almost at its lowest price too, but it fell in the last week.")
    return facts, because, f"{own} {mine} was almost at its lowest price too, but it {{B2}}."


def _business(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    facts = [
        Fact("A1", f"is in the same industry as {card.company}", (), True),
        Fact("B1", "is in another industry", (), True),
    ]
    because = ["The same bad news can hit all companies of one industry."]
    own = f"{right} {{A1}}, so the same bad news can hit both. {mine} {{B1}}."
    return facts, because, own


def _steps(card: Card, given: str, both: Names) -> Parts:
    right, mine = both
    (steps, week, now), (other, other_week, other_now) = (
        card.cells[slot] for slot in (card.answer, given)
    )
    ups, other_ups = (sum(one > 0 for one in row) for row in (steps, other))
    many = 2 * other_ups > len(other)
    count, cost = "went up on {} of the last 5 days", "cost {} today and {} 1 week ago"
    facts = [
        Fact("A1", count, (str(ups),), not many),
        Fact("A2", cost, (dollars(now), dollars(week)), many),
        Fact("B1", count if many else count.replace("on", "on only"), (str(other_ups),), not many),
    ]
    because = [f"{right} went up on most of the days, but it cost less than 1 week ago."]
    own = f"{right} {{A1}}, but it {{A2}}. {mine} {{B1}}"
    if not many:
        because.append(f"{mine} did not go up on most of the days.")
        return facts, because, f"{own}."
    facts.append(Fact("B2", cost, (dollars(other_now), dollars(other_week)), True))
    because.append(f"{mine} went up on most of the days too, but it did not cost less.")
    return facts, because, f"{own} too, but it {{B2}}, so it did not cost less."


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
