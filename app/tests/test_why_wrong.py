"""Why was the answer to the Joker wrong? Every explanation is written by hand here."""

import re

import psycopg
import pytest
from clicks import in_order
from play_card_case import CardCase, ask_case, read_card_cases
from play_case import name_of
from psycopg_pool import ConnectionPool
from test_after import CELLS, MOVES, NAMES

from stock_app.cards import WORDS, Card, Kind
from stock_app.game import Games
from stock_app.joker import Missed, show_missed
from stock_app.question import Clue
from stock_app.why_card import why_card
from stock_app.why_hints import why_hints
from stock_app.why_parts import WhyWrong, fill
from stock_app.why_wrong import read_why_wrong

ADVICE = re.compile(
    r"\b(buy|sell|invest|should|must|will|tomorrow|next|better|good idea)\b", re.IGNORECASE
)
# For the same right stock, another way to be wrong.
OTHER: dict[Kind, tuple] = {
    "bounce": (20, 10),
    "pullback": (-20, -10),
    "uptrend": (1_500, 1_100, 1_000, 1_200),
    "52-week low": (1_000, 1_040, -21),
    "weekly return": ((1, -1, -1, 1, -1), 100, 90),
    "percent return": (90_000, 2_000, 23),
    "concentration": (1, 10_005, 10_005),
}
BY_HAND: dict[Kind, str] = {
    "price chart": "The chart fell and then rose. Ford did the same: from $10.00 it fell to $9.00,"
    " then it rose to $12.50. Nike stayed the same and then fell.",
    "percent return": "$1,000 in Ford became $1,268, more than in any other stock. $1,000 in Nike"
    " became $947.",
    "volatility": "Ford fell 4.2% today, and on a usual day it moves only 1.3%. Nike rose 0.5%"
    " today, and on a usual day it moves 2.0%. So the surprise was Ford.",
    "bounce": "Ford fell 8.0% in the last month, but rose 3.0% in the last week. Nike had a bad"
    " month too, but it also fell in the last week, by 1.0%.",
    "pullback": "Ford rose 8.0% in the last month, but fell 3.0% in the last week. Nike had a good"
    " month too, but it also rose in the last week, by 1.0%.",
    "uptrend": "Ford cost $13.00, more than 1 week, 1 month and 1 year ago. Nike cost $0.02, but 1"
    " week ago it was $0.03.",
    "concentration": "You had $2,504.44 in Ford and only $10.05 in Nike. 10% of more money is more,"
    " so with Ford you would lose the most.",
    "52-week low": "Ford cost $10.50, almost its lowest price of $10.00, and it rose 2.1% in the"
    " last week. Nike cost $20.00, far above its lowest price of $10.00.",
    "diversification": "Ford and Coca-Cola are in the same industry, so the same bad news can hit"
    " both. Nike is in another industry.",
    "weekly return": "Ford went up on 4 of the last 5 days, but it cost $45.00 today and $45.66 1"
    " week ago. Nike went up on 5 days, but it cost more today than 1 week ago: $1.05 and $1.00.",
}
OTHER_BY_HAND: dict[Kind, str] = {
    "percent return": "$1,000 in Ford became $1,268, more than in any other stock. $1,000 in Nike"
    " became $1,023. One share of Nike made more dollars, but it costs a lot more too.",
    "bounce": "Ford fell 8.0% in the last month, but rose 3.0% in the last week. Nike does not fit,"
    " because it had a good month: it rose 2.0%.",
    "pullback": "Ford rose 8.0% in the last month, but fell 3.0% in the last week. Nike does not"
    " fit, because it had a bad month: it fell 2.0%.",
    "uptrend": "Ford cost $13.00, more than 1 week, 1 month and 1 year ago. Nike cost $12.00, but 1"
    " year ago it was $15.00.",
    "concentration": "You had $2,504.44 in Ford and only $100.05 in Nike. 10% of more money is"
    " more, so with Ford you would lose the most. One share of Nike costs more, but that does not"
    " count here.",
    "52-week low": "Ford cost $10.50, almost its lowest price of $10.00, and it rose 2.1% in the"
    " last week. Nike was almost at its lowest price too, but it fell 2.1% in the last week.",
    "weekly return": "Ford went up on 4 of the last 5 days, but it cost $45.00 today and $45.66 1"
    " week ago. Nike went up on only 2 of the 5 days.",
}


def card(kind: Kind, mine: tuple | None = None) -> Card:
    cells = CELLS[kind] | ({"B": mine} if mine else {})
    return Card(kind, WORDS[kind], cells, "A", company="Coca-Cola", moves=MOVES)


def is_complete(why: WhyWrong) -> None:
    """The keys, the needed numbers and the words are right for the AI too."""
    keys = [one.key for one in why.numbers]
    used = re.findall(r"\{(\w+)\}", why.own)
    assert len(keys) == len({*keys})
    assert {*used} <= {*keys}
    assert {one.key for one in why.numbers if one.must} <= {*used}
    assert "{" not in why.text
    for one in why.numbers:
        assert (why.right if one.key[0] == "A" else why.given) in one.says
    ways = {"rose": 1, "made you": 1, "fell": -1, "cost you": -1}
    numbers = {one.key: one for one in why.numbers}
    for verb, key in re.findall(r"\b(rose|fell|made you|cost you) \{(\w+)\}", why.own):
        assert numbers[key].way == ways[verb]
        assert verb.split()[0] in numbers[key].says
    assert why.because
    assert not re.search(r"\d+\.\d|\$|\{", " ".join(why.because))
    assert why.question.endswith("?")
    assert not re.search(r"\*\*|\{", why.question)
    assert not ADVICE.search(f"{why.text} {why.tip} {' '.join(why.because)}")
    assert why.tip.endswith(".")


@pytest.mark.parametrize("kind", WORDS)
def test_every_card(kind: Kind) -> None:
    why = why_card(card(kind), "B", NAMES)
    assert why.text == BY_HAND[kind]
    assert (why.right, why.given) == ("Ford", "Nike")
    is_complete(why)


@pytest.mark.parametrize("kind", OTHER)
def test_another_way_to_be_wrong(kind: Kind) -> None:
    why = why_card(card(kind, OTHER[kind]), "B", NAMES)
    assert why.text == OTHER_BY_HAND[kind]
    is_complete(why)


HINTS = [
    (
        [Clue("calm", "lowest")],
        ([13], [20]),
        "Which stock is the calmest?",
        "Ford moved 1.3% on a normal day, and Nike 2.0%. So Ford was the calmest.",
    ),
    (
        [Clue("high", "highest")],
        ([26], [7]),
        "Which stock is the furthest below its yearly high?",
        "Ford was 2.6% below its yearly high, and Nike 0.7%. So Ford was the furthest below its"
        " yearly high.",
    ),
    (
        [Clue("high", "lowest")],
        ([0], [80]),
        "Which stock is the closest to its yearly high?",
        "Ford was 0.0% below its yearly high, and Nike 8.0%. So Ford was the closest to its yearly"
        " high.",
    ),
    (
        [Clue("busy", "highest")],
        ([31], [9]),
        "Which stock is the busiest today?",
        "Ford was traded 3.1 times as much as usual, and Nike 0.9 times. So Ford was the busiest"
        " today.",
    ),
    (
        [Clue("week", "fell"), Clue("calm", "highest")],
        ([-20, 31], [-4, 9]),
        "Of the stocks that fell this week, which one moves the most on a normal day?",
        "Both fell in the last week. Ford moved 3.1% on a normal day, and Nike 0.9%. So Ford moved"
        " the most on a normal day.",
    ),
    (
        [Clue("week", "fell"), Clue("calm", "highest")],
        ([-20, 31], [4, 9]),
        "Of the stocks that fell this week, which one moves the most on a normal day?",
        "Ford fell 2.0% in the last week. Nike does not fit, because it rose 0.4% in the last"
        " week.",
    ),
    (
        [Clue("today", "rose"), Clue("month", "fell")],
        ([5, -31], [4, 0]),
        "Which stock rose today but fell this month?",
        "Both rose today. Ford fell 3.1% in the last month. Nike does not fit, because it did not"
        " change in the last month.",
    ),
    (
        [Clue("month", "rose"), Clue("week", "lowest")],
        ([31, -40], [12, 5]),
        "Of the stocks that rose this month, which one fell the most this week?",
        "Both rose in the last month. Ford fell 4.0% in the last week, and Nike rose 0.5%. So Ford"
        " fell the most in the last week.",
    ),
    (
        [Clue("mine", "lowest")],
        ([-1_250], [300]),
        "Which of your stocks cost you the most money today?",
        "Ford cost you $12.50 today, and Nike made you $3.00. So Ford cost you the most money"
        " today.",
    ),
    (
        [Clue("mine", "highest")],
        ([1_250], [None]),
        "Which of your stocks made you the most money today?",
        "Ford made you $12.50 today. You had no shares of Nike.",
    ),
]


@pytest.mark.parametrize(("clues", "numbers", "question", "text"), HINTS)
def test_every_hint(clues: list, numbers: tuple, question: str, text: str) -> None:
    kind = "portfolio" if clues[0].number == "mine" else "detective"
    missed = Missed(
        kind=kind,
        clues=[clue._asdict() for clue in clues],
        numbers=dict(zip("AB", numbers, strict=True)),
        answer="A",
        given="B",
    )
    why = why_hints(missed, NAMES)
    assert (why.question, why.text) == (question, text)
    is_complete(why)


def test_the_same_price_is_not_more() -> None:
    why = why_card(card("uptrend", (1, 2, 5, 5)), "B", NAMES)
    assert why.text.endswith("Nike cost $0.05, but 1 week ago it was $0.05.")


def test_the_first_hint_decides_if_it_misses_both() -> None:
    clues = [Clue("today", "rose")._asdict(), Clue("month", "fell")._asdict()]
    missed = Missed(
        kind="detective",
        clues=clues,
        numbers={"A": [5, -31], "B": [-4, 12]},
        answer="A",
        given="B",
    )
    assert why_hints(missed, NAMES).text == (
        "Ford rose 0.5% today. Nike does not fit, because it fell 0.4% today."
    )


def test_only_known_keys_are_filled() -> None:
    why = why_card(card("bounce"), "B", NAMES)
    assert fill("Ford rose {A2}.", why.numbers) == "Ford rose 3.0%."
    with pytest.raises(KeyError):
        fill("Ford rose {A9}.", why.numbers)


# The made-up cards of the other two kinds have no numbers. They are done by hand above.
PLAYED = [one for one in read_card_cases() if one.kind not in ("uptrend", "weekly return")]


@pytest.mark.parametrize("case", PLAYED, ids=lambda case: case.kind)
def test_in_a_real_level(pool: ConnectionPool, market: psycopg.Connection, case: CardCase) -> None:
    """The right stock, and only numbers that the yellow box has too, or that are its own words."""
    games = Games(pool, in_order, rules=3)
    games.create_tables()
    ask_case(games, market, case, "me")
    now = games.answer("me", 1, case.day, case.given)
    why = read_why_wrong(market, now)
    assert f"You said {why.given}, but the right answer was {why.right}." in case.lesson
    names = {slot: name_of(slot) for slot in "ABCDE"}
    yellow = " ".join(show_missed(market, now, names).lines)
    for number in re.findall(r"\$[\d,.]+\d|\d+\.\d%", why.text):
        assert number in yellow
    is_complete(why)
