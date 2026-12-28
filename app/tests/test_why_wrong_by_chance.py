"""Many random questions and every wrong answer to them: each one can be explained."""

from random import Random

from test_why_wrong import is_complete

from stock_app.cards import WORDS
from stock_app.facts import Facts
from stock_app.joker import Missed
from stock_app.past import Chart, Past
from stock_app.patterns import possible
from stock_app.question import KINDS, Mine, _possible
from stock_app.why_card import why_card
from stock_app.why_hints import why_hints

STOCKS = ("COST", "MAR", "DIS", "LULU", "JNJ")
NAMES = dict(zip("ABCDE", ("Costco", "Marriott", "Disney", "Lululemon", "Johnson"), strict=True))


def past(chance: Random, stock: str) -> Past:
    prices = [chance.randint(900, 1_100) for _ in range(63)]
    return Past(
        stock=stock,
        now=prices[-1],
        week=prices[-6],
        month=prices[-22],
        quarter=prices[0],
        year=chance.randint(800, 1_200),
        low=chance.choice([min(prices), min(prices) - 150]),
        last=tuple(prices[-6:]),
        calm=chance.randint(5, 40),
        chart=Chart(tuple(prices), (0, 41, 62)),
    )


def test_cards_by_chance() -> None:
    chance, seen = Random(188), set()
    for _ in range(400):
        stocks = {slot: past(chance, one) for slot, one in zip("ABCDE", STOCKS, strict=True)}
        mine = {slot: chance.randint(0, 9) for slot in "ABCDE"}
        for card in possible(stocks, mine, {"WMT": "Walmart", "DG": "Dollar General"}):
            for given in set(card.cells) - {card.answer}:
                is_complete(why_card(card, given, NAMES))
                seen.add(card.kind)
    assert seen == set(WORDS)


def test_hints_by_chance() -> None:
    chance, count = Random(188), 0
    for _ in range(60):
        facts = {
            slot: Facts(
                *(chance.randint(-40, 40) for _ in range(4)),
                calm=chance.randint(5, 40),
                high=chance.randint(0, 300),
                busy=chance.randint(2, 50),
            )
            for slot in "ABCDE"
        }
        mine = {slot: Mine(chance.randint(0, 5), chance.randint(-90, 90)) for slot in "ABCDE"}
        money = {
            slot: own.shares * own.change if own.shares else None for slot, own in mine.items()
        }
        for kind in {kind for kinds in KINDS.values() for kind in kinds}:
            for question in _possible(kind, facts, mine):
                numbers = {
                    slot: [
                        money[slot] if clue.number == "mine" else getattr(facts[slot], clue.number)
                        for clue in question.clues
                    ]
                    for slot in "ABCDE"
                }
                clues = [clue._asdict() for clue in question.clues]
                for given in set("ABCDE") - {question.answer}:
                    is_complete(
                        why_hints(
                            Missed(
                                kind=kind,
                                clues=clues,
                                numbers=numbers,
                                answer=question.answer,
                                given=given,
                            ),
                            NAMES,
                        )
                    )
                    count += 1
    assert count > 1_000
