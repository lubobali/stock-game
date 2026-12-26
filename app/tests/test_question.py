"""The Joker's questions. Every one has exactly one right answer, and it stands on the page."""

import random
from collections import Counter

import pytest

from stock_app.facts import Facts
from stock_app.question import Clue, Mine, Question, answer_of, ask

SLOTS = "ABCDE"
# today, week, month, year, calm, high, busy: all in tenths
FIVE = {
    "A": Facts(3, -21, 40, 120, 9, 50, 10),
    "B": Facts(4, 14, -20, 80, 8, 60, 11),
    "C": Facts(-5, -32, -30, -70, 19, 70, 12),
    "D": Facts(6, -8, -10, 200, 16, 80, 13),
    "E": Facts(-1, 6, 50, -10, 7, 90, 14),
}
FELL, ROSE = Clue("week", "fell"), Clue("month", "rose")
CALMEST = Clue("calm", "lowest")


def first(count: int) -> int:
    return 0


def test_the_question_of_the_picture() -> None:
    """A, C and D fell this week. B and E are calmer than A, but they did not fall."""
    assert answer_of((FELL, CALMEST), FIVE) == "A"


def test_two_facts_that_only_one_stock_has() -> None:
    assert answer_of((FELL, ROSE), FIVE) == "A"


def test_one_fact_about_all_five() -> None:
    assert answer_of((CALMEST,), FIVE) == "E"
    assert answer_of((Clue("high", "highest"),), FIVE) == "E"


def test_a_group_of_two_is_enough_for_a_question() -> None:
    """Only A and B fell this week. Of these two A is calmer, and of all five it is C."""
    same = Facts(0, 0, 0, None, 10, 50, None)
    shown = dict.fromkeys(SLOTS, same) | {
        "A": same._replace(week=-10, calm=12),
        "B": same._replace(week=-10, calm=15),
        "C": same._replace(calm=8),
    }
    found = {ask(11, shown, {}, {}, random.Random(n).randrange) for n in range(50)}
    assert Question("detective", (FELL, CALMEST), "A") in found


def test_equal_numbers_have_no_answer() -> None:
    """The page shows 0.7% for both, so nobody can say which one is calmer."""
    shown = FIVE | {"B": FIVE["B"]._replace(calm=7)}
    assert answer_of((CALMEST,), shown) is None
    assert answer_of((FELL, CALMEST), shown) == "A"


def test_zero_did_not_fall_and_did_not_rise() -> None:
    shown = FIVE | {"A": FIVE["A"]._replace(week=0)}
    assert answer_of((FELL, CALMEST), shown) == "D"
    assert answer_of((Clue("week", "rose"), CALMEST), shown) == "E"


def test_a_missing_number_is_never_in_a_question() -> None:
    shown = FIVE | {"C": FIVE["C"]._replace(year=None, busy=None)}
    for day in (1, 11):
        for number in range(200):
            question = ask(day, shown, {}, Counter(), random.Random(number).randrange)
            assert question is not None
            assert not {"year", "busy"} & {clue.number for clue in question.clues}


@pytest.mark.parametrize(("day", "kind"), [(1, "risk"), (11, "detective"), (21, "detective")])
def test_every_part_has_its_own_kind(day: int, kind: str) -> None:
    """On day 21 this player owns nothing, so it is a detective question."""
    question = ask(day, FIVE, {}, Counter(), first)
    assert question is not None
    assert question.kind == kind


def test_which_of_my_stocks_made_the_most_today() -> None:
    """A: 10 x $0.50 = $5. B: 2 x $4 = $8. C: 100 x -$1 = -$100."""
    mine = {"A": Mine(10, 50), "B": Mine(2, 400), "C": Mine(100, -100)}
    most = ask(21, FIVE, mine, Counter(), first)
    assert most == Question("portfolio", (Clue("mine", "highest"),), "B")
    least = ask(21, FIVE, mine, Counter(most.clues), first)
    assert least == Question("portfolio", (Clue("mine", "lowest"),), "C")


def test_two_stocks_are_too_few_for_a_question_about_them() -> None:
    mine = {"A": Mine(10, 50), "B": Mine(2, 400)}
    question = ask(21, FIVE, mine, Counter(), first)
    assert question is not None
    assert question.kind == "detective"


def test_nothing_made_money_so_the_question_is_about_the_loss() -> None:
    mine = {"A": Mine(10, -50), "B": Mine(2, -400), "C": Mine(1, 0)}
    question = ask(21, FIVE, mine, Counter(), first)
    assert question == Question("portfolio", (Clue("mine", "lowest"),), "B")


@pytest.mark.parametrize(("sign", "look"), [(1, "highest"), (-1, "lowest")])
def test_a_win_is_not_called_a_loss(sign: int, look: str) -> None:
    """All three won, so nothing "cost the most". And the other way round."""
    mine = {"A": Mine(1, sign * 10), "B": Mine(1, sign * 20), "C": Mine(1, sign * 30)}
    questions = [ask(21, FIVE, mine, {}, random.Random(n).randrange) for n in range(20)]
    assert {q and q.clues for q in questions} == {(Clue("mine", look),)}


def test_a_stock_without_shares_is_not_mine() -> None:
    mine = {"A": Mine(10, 50), "B": Mine(2, 400), "C": Mine(0, -100)}
    question = ask(21, FIVE, mine, Counter(), first)
    assert question is not None
    assert question.kind == "detective"


def test_equal_money_is_not_asked() -> None:
    mine = {"A": Mine(10, 50), "B": Mine(5, 100), "C": Mine(1, 0)}
    question = ask(21, FIVE, mine, Counter(), first)
    assert question is not None
    assert question.kind == "detective"


def test_stocks_that_look_the_same_have_no_question() -> None:
    same = dict.fromkeys(SLOTS, FIVE["A"])
    assert [ask(day, same, {}, Counter(), first) for day in (1, 11, 21)] == [None] * 3


def test_a_risk_question_is_asked_if_there_is_nothing_for_a_detective() -> None:
    flat = {slot: Facts(0, 0, 0, 0, calm, 50, 10) for slot, calm in zip(SLOTS, range(5), strict=1)}
    question = ask(11, flat, {}, Counter(), first)
    assert question is not None
    assert question.kind == "risk"


def test_only_the_days_of_the_joker_have_a_question() -> None:
    with pytest.raises(ValueError, match="day 2"):
        ask(2, FIVE, {}, Counter(), first)


def _solve(question: Question, shown: dict[str, Facts]) -> list[str]:
    """A second way to solve it, stock by stock, like a person with the table in front of them."""
    left = list(shown)
    for number, look in question.clues:
        value = {slot: getattr(shown[slot], number) for slot in left}
        if look == "fell":
            left = [slot for slot in left if value[slot] < 0]
        elif look == "rose":
            left = [slot for slot in left if value[slot] > 0]
        else:
            sign = 1 if look == "lowest" else -1
            left = [s for s in left if all(sign * value[s] <= sign * value[o] for o in left)]
    return left


def _made_up(dice: random.Random) -> dict[str, Facts]:
    return {
        slot: Facts(
            *(dice.randrange(-20, 21), dice.randrange(-40, 41), dice.randrange(-90, 91)),
            *(dice.choice([None, dice.randrange(-300, 301)]), dice.randrange(5, 30)),
            *(dice.randrange(0, 90), dice.choice([None, dice.randrange(5, 20)])),
        )
        for slot in SLOTS
    }


def test_a_second_program_solves_every_question() -> None:
    dice = random.Random(7)
    seen: Counter[str] = Counter()
    for _ in range(3_000):
        shown = _made_up(dice)
        question = ask(dice.choice([1, 11]), shown, {}, Counter(), dice.randrange)
        if question is None:
            continue
        seen[question.kind] += 1
        assert _solve(question, shown) == [question.answer]
        if question.kind == "detective":
            one, two = question.clues
            assert one.number != two.number
            assert 2 <= len(_solve(question._replace(clues=(one,)), shown)) <= 4
            # Both facts are needed: the second one alone does not name the answer.
            assert _solve(question._replace(clues=(two,)), shown) != [question.answer]
            # "Fell the most" is never said about a stock that rose.
            value = getattr(shown[question.answer], two.number)
            if two.number in ("today", "week", "month", "year"):
                assert (value < 0) == (two.look in ("fell", "lowest"))
    assert min(seen["risk"], seen["detective"]) > 1_000


def test_a_game_does_not_repeat_itself() -> None:
    """At most 7 tries in a game, so 7 questions of a kind. The clues are used equally often."""
    dice = random.Random(3)
    for _ in range(100):
        used: Counter[Clue] = Counter()
        asked = []
        for _ in range(7):
            shown = {
                slot: facts._replace(year=facts.year or 1, busy=facts.busy or 1)
                for slot, facts in _made_up(dice).items()
            }
            question = ask(11, shown, {}, used, dice.randrange)
            assert question is not None
            asked.append(question.clues)
            used.update(question.clues)
        assert len(set(asked)) == 7
        assert max(used.values()) <= 3


def test_the_place_in_the_list_says_nothing_about_the_answer() -> None:
    dice = random.Random(5)
    for day in (1, 11):
        answers = Counter(
            question.answer
            for _ in range(5_000)
            if (question := ask(day, _made_up(dice), {}, Counter(), dice.randrange))
        )
        total = sum(answers.values())
        assert all(0.17 < answers[slot] / total < 0.23 for slot in SLOTS)
