"""The sentences of the Joker, for every question that is possible. The page makes them itself."""

from itertools import product
from types import SimpleNamespace

import pytest
from clicks import IPHONE, Open

from stock_app.question import Clue, answer_of


def every_way() -> list[list[Clue]]:
    moves, alone = ("today", "week", "month", "year"), ("calm", "high", "busy")
    most, flags = ("lowest", "highest"), ("fell", "rose")
    ways = [[Clue(number, look)] for number in (*alone, "mine") for look in most]
    seconds = [*product((*moves, *alone), most), *product(moves, flags)]
    for first in product(moves, flags):
        ways += [[Clue(*first), Clue(*second)] for second in seconds if second[0] != first[0]]
    return ways


def test_every_example_is_solved_right(open_game: Open) -> None:
    """Python solves it, by the rules of the real questions. B is always the only answer."""
    ways = every_way()
    assert len(ways) == 8 + 8 * (2 * 6 + 2 * 3)
    found = open_game(IPHONE).evaluate(
        "async (ways) => { const { example } = await import('/static/help.js');"
        " return ways.map((clues) => example(clues)); }",
        [[clue._asdict() for clue in way] for way in ways],
    )
    for way, stocks in zip(ways, found, strict=True):
        facts = {
            slot: SimpleNamespace(**dict(zip((clue.number for clue in way), numbers, strict=True)))
            for slot, numbers in stocks.items()
        }
        assert answer_of(tuple(way), facts) == "B", way
        if len(way) == 2:  # The second number alone is not enough, as in the real game.
            assert answer_of((way[1],), facts) != "B", way


def test_every_question_can_be_read(open_game: Open) -> None:
    found = open_game(IPHONE).evaluate(
        """async (ways) => {
            const { questionWords } = await import('/static/question.js');
            const { make } = await import('/static/page.js');
            const read = (clues) => make("p", {}, questionWords({ kind: "", clues })).textContent;
            return ways.map(read);
        }""",
        [[clue._asdict() for clue in way] for way in every_way()],
    )
    assert len(set(found)) == len(found)
    assert not [text for text in found if "undefined" in text or not text.endswith("?")]
    assert "Of the stocks that fell this week, which one is the calmest?" in found
    assert "Which stock fell this week but rose this month?" in found
    assert "Which stock rose this week and rose this month?" in found
    assert found[:8] == [
        "Which stock is the calmest?",
        "Which stock moves the most on a normal day?",
        "Which stock is the closest to its yearly high?",
        "Which stock is the furthest below its yearly high?",
        "Which stock is the quietest today?",
        "Which stock is the busiest today?",
        "Which stock cost you the most money today?",
        "Which stock made you the most money today?",
    ]


@pytest.mark.parametrize(
    ("clues", "sentence"),
    [
        (["week fell", "calm lowest"], "2 stocks fell this week. Of these, Nike is the calmest."),
        (
            ["week rose", "calm highest"],
            "3 stocks rose this week. Of these, Nike moves the most on a normal day.",
        ),
        (["week fell", "month rose"], "Nike fell this week but rose this month."),
        (["week fell"], "Nike fell this week."),
    ],
)
def test_the_reason_is_true(open_game: Open, clues: list[str], sentence: str) -> None:
    ways = [dict(zip(("number", "look"), clue.split(), strict=True)) for clue in clues]
    numbers = dict(zip("ABCDE", ([-5, 1], [-1, 9], [4, 2], [7, 3], [1, 1]), strict=True))
    assert sentence == open_game(IPHONE).evaluate(
        "async (question) => (await import('/static/question.js')).reason(question, 'Nike')",
        {"clues": ways, "numbers": numbers},
    )


def test_the_page_finds_the_real_mistake(open_game: Open) -> None:
    """In every example A misses the second clue, and C the first one."""
    found = open_game(IPHONE).evaluate(
        """async (ways) => {
            const { example } = await import('/static/help.js');
            const { mistake } = await import('/static/question.js');
            const { make } = await import('/static/page.js');
            const names = { A: "Alpha", B: "Bravo", C: "Coca" };
            const say = (clues, given) => {
                const question = { clues, numbers: example(clues), answer: "B", given };
                return mistake(question, names).map((line) => make("p", {}, line).textContent);
            };
            return ways.map((clues) => [say(clues, "A"), say(clues, "C")]);
        }""",
        [[clue._asdict() for clue in way] for way in every_way()],
    )
    flags = {"fell": "fall", "rose": "rise"}
    for way, (alpha, coca) in zip(every_way(), found, strict=True):
        for said, name, clue in ((alpha, "Alpha", way[-1]), (coca, "Coca", way[0])):
            if clue.look in flags:
                assert said[0].startswith(f"{name} did not {flags[clue.look]} "), (way, said)
                assert said[1].startswith("Bravo did: "), (way, said)
                down = "\u25bc"
                assert (down in said[1], down in said[0]) == (
                    clue.look == "fell",
                    clue.look != "fell",
                )
            else:
                assert said[0].startswith("Bravo "), (way, said)
                assert said[1].startswith(f"{name}: "), (way, said)
