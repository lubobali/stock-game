"""What can be the reason for a lost level. Python measures each one, so all of them are true.

The AI chooses the best one of these and says it in its own words. Without the AI the first one
comes, in our words. Buying and selling often is no reason: trades cost nothing in this game.
"""

from collections.abc import Iterator
from typing import Literal, NamedTuple

from stock_app.market import START_CASH
from stock_app.review import Held, Review
from stock_app.words import dollars, moved, percent

Kind = Literal[
    *("joker", "never_bought", "same_money", "one_stock", "after_jump", "many_fell"),
    *("kept_falling", "lost_most", "sold_early", "cash", "bots_better"),
]

# So much of the money in one stock is a lot, and so much without any stock too. In percent.
A_LOT = 60
MOSTLY_CASH = 50
# In tenths of a percent.
JUMP = 50
FALL = -50
DAYS_KEPT = 3
# In cents. A loss below this is small.
SMALL = 10_000
RISE = 50
SAME = "same money as a bot"


class Cause(NamedTuple):
    """`text` is true and complete. `must_say`: an answer about it has all of these words."""

    kind: Kind
    text: str
    must_say: list[str]


def find_causes(review: Review) -> list[Cause]:
    """Every reason that fits, the strongest one first."""
    return list(_all(review))


def _all(review: Review) -> Iterator[Cause]:
    if review.why == "question":
        last = review.missed[-1]
        text = f"On day {last.day}: {review.lesson.text}"
        yield Cause("joker", text, [last.given, last.right])
        return
    if review.why == "bots" and review.total in review.bots.values():
        yield Cause("same_money", "You had the same money as a bot. That is not ahead.", [SAME])
    if not review.held:
        yield Cause(
            "never_bought", "You never bought a stock, so your money did not grow.", ["bought"]
        )
        return
    yield from _losses(review)
    if review.why == "bots":
        yield from _too_little(review)


def _losses(review: Review) -> Iterator[Cause]:
    """Only a loss that matters. After day 30 a small one explains nothing."""
    if not review.losers or (review.why == "bots" and -review.losers[0].profit < SMALL):
        return
    worst, lost = review.losers[0], sum(one.profit for one in review.losers)
    cost = f"{worst.name} cost you {dollars(worst.profit)}."
    if worst.most >= A_LOT:
        fell = (
            f" Its price {moved(worst.moved)} up to day {worst.until}." if worst.moved < 0 else ""
        )
        yield Cause("one_stock", f"{_most(worst)}{fell} {cost}", [worst.name, f"{worst.most}%"])
    if worst.week >= JUMP:
        text = (
            f"You bought {worst.name} on day {worst.buys[0]}, after it rose"
            f" {percent(worst.week)} in a week. {cost}"
        )
        yield Cause("after_jump", text, [worst.name, percent(worst.week)])
    many, all_of_them = len(review.losers), len(review.held)
    if many >= 3 and 3 * many >= 2 * all_of_them and 2 * worst.profit > lost:
        names = [one.name for one in review.losers]
        text = f"Most of your stocks lost money: {', '.join(names)}."
        yield Cause("many_fell", text, names[:2])
    if worst.most >= A_LOT:
        return
    if worst.moved <= FALL and worst.until - worst.buys[0] >= DAYS_KEPT:
        yield Cause("kept_falling", f"{_kept(worst)} {cost}", [worst.name, percent(worst.moved)])
    else:
        yield Cause("lost_most", cost, [worst.name, dollars(worst.profit)])


def _too_little(review: Review) -> Iterator[Cause]:
    sold = [one for one in review.held if one.later is not None and one.later >= RISE]
    if sold:
        first = max(sold, key=lambda one: (one.most * one.later, one.name))
        text = (
            f"You sold {first.name} on day {first.until}."
            f" After that it rose {percent(first.later)} up to day {review.day}."
        )
        yield Cause("sold_early", text, [first.name, percent(first.later)])
    if review.cash >= MOSTLY_CASH:
        text = f"On average, {review.cash}% of your money was cash. Cash does not grow."
        yield Cause("cash", text, [f"{review.cash}%", "cash"])
    if review.total in review.bots.values():
        return
    if review.total > START_CASH:
        text = f"You made {dollars(review.total - START_CASH)}, but {_better(review)}."
        yield Cause("bots_better", text, [_better(review)])
    elif all(-one.profit < SMALL for one in review.losers):
        text = (
            f"You ended with {dollars(review.total)}. Your stocks changed little, and"
            f" {_better(review)}."
        )
        yield Cause("bots_better", text, [_better(review)])


def _better(review: Review) -> str:
    """Never "the bots", because the player can be ahead of some of them."""
    return f"{review.behind} {'bot' if review.behind == 1 else 'bots'} had more money"


def _most(one: Held) -> str:
    return f"On day {one.most_on} you had {one.most}% of your money in {one.name}."


def _kept(one: Held) -> str:
    return (
        f"You had {one.name} from day {one.buys[0]} to day {one.until},"
        f" and its price {moved(one.moved)}."
    )


def about_the_end(review: Review) -> str:
    """How the level was lost. The page says it after every text, so the AI never has to."""
    if review.why == "danger":
        return f"Your money fell below $9,500 on day {review.day}."
    if review.why == "question":
        lost = "took your last life" if review.last_life else "cost you a life"
        return f"The wrong answer {lost}."
    return f"On day 30 you were ahead of {review.ahead_of} of 4 bots. You needed {review.need}."


def about_stocks(review: Review) -> list[str]:
    """One line for each stock that the player had, the biggest loss first."""
    lines = []
    for one in sorted(review.held, key=lambda one: (one.profit, one.name)):
        money = "It changed nothing." if one.profit == 0 else ""
        if one.profit:
            money = f"It {'made' if one.profit > 0 else 'cost'} you {dollars(one.profit)}."
        lines.append(f"{_most(one)} {_kept(one)} {money}")
    return lines
