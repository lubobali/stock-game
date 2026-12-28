"""Our code says how the level was lost. The AI only explains the mistake before that."""

from collections.abc import Callable

import psycopg
import pytest
from clicks import in_order
from play_coach_case import play_coach_case, read_coach_cases
from psycopg_pool import ConnectionPool

from stock_app.game import Games
from stock_app.reasons import about_the_end, find_causes
from stock_app.review import Review, read_review
from stock_app.review_check import problem
from stock_app.rules import bots_to_beat
from stock_app.saves import ended_levels
from stock_app.talk import read_answer, told

Play = Callable[[int], Review]


@pytest.fixture
def play(pool: ConnectionPool, market: psycopg.Connection) -> Play:
    games = Games(pool, in_order)
    games.create_tables()

    def review_of(number: int) -> Review:
        now = play_coach_case(games, market, read_coach_cases()[number - 1], "me")
        end = ended_levels(market, "me", now.game, now.step)[-1]
        return read_review(market, now, end.why, bots_to_beat(now.stage))

    return review_of


def answer(review: Review, kind: str, text: str) -> tuple[str, str, str | None]:
    letter = "ABCDEFGHIJK"[sorted(one.kind for one in find_causes(review)).index(kind)]
    return read_answer(f"{letter}: {text}", review)


def won(review: Review) -> str:
    """The two winners of case 17, with their real numbers."""
    parts = [f"${one.profit / 100:,.2f} from {one.name}" for one in review.held]
    return f"You made {' and '.join(parts)}"


@pytest.mark.parametrize(("number", "end"), [(1, "below $9,500 on day 13."), (6, "You needed 2.")])
def test_the_page_adds_how_the_level_was_lost(play: Play, number: int, end: str) -> None:
    review = play(number)
    cause = find_causes(review)[0]
    text, kind, wrong = answer(review, cause.kind, cause.text)
    assert (text, kind, wrong) == (f"{cause.text} {about_the_end(review)}", cause.kind, None)
    assert text.endswith(end)


@pytest.mark.parametrize(
    "more",
    [
        "The bots were ahead of you.",
        "That loss made you finish behind all the bots.",
        "So you lost the level.",
        "So you lost.",
        "That made you lose.",
        "That loss was big enough to drop your total score.",
        "The other stocks did not hurt enough to keep you ahead.",
        "Your money fell below $9,500.",
        "That took your last life.",
        "You did not reach the goal.",
        "That is why you did not win.",
        "4 bots had more money.",
        "2 bots had more money.",
    ],
)
def test_the_page_does_not_show_the_end_of_the_ai(play: Play, more: str) -> None:
    review = play(17)
    text = f"{won(review)}, but 3 bots had more money."
    shown = (f"{text} {about_the_end(review)}", "bots_better", None)
    assert answer(review, "bots_better", text) == shown
    assert answer(review, "bots_better", f"{text} {more}") == shown
    assert answer(review, "bots_better", f"{text} {more} {more}") == shown
    assert answer(review, "bots_better", f"{more} {text}") == shown
    assert answer(review, "bots_better", f"{more} That was bad. {text}")[2] is not None


def test_a_true_last_sentence_stays(play: Play) -> None:
    review = play(6)
    cause = find_causes(review)[0]
    more = "That hurt your money."
    text = answer(review, cause.kind, f"{cause.text} {more} So you lost the level.")[0]
    assert text == f"{cause.text} {more} {about_the_end(review)}"


def test_the_reason_must_be_in_the_part_that_stays(play: Play) -> None:
    """Here the only number is in the last sentence, and this one is cut off."""
    review = play(1)
    text = "You bought Harbor Coffee. With 95% of your money in it you lost the level."
    assert answer(review, "one_stock", text)[2] == "missing"
    assert answer(review, "one_stock", "Harbor Coffee had 95%, so you lost the level.")[2] == "end"


def test_a_loss_is_not_a_lot_of_the_cash(play: Play) -> None:
    review = play(6)
    cause = find_causes(review)[0]
    text = f"{cause.text} It took a lot of cash away."
    assert problem(text, review, cause) == "big"
    assert answer(review, cause.kind, text) == answer(review, cause.kind, cause.text)


@pytest.mark.parametrize(
    ("more", "why"),
    [
        ("That big drop hurt your money.", "big"),
        ("That drop hurt your cash.", "big"),
        ("The stock kept falling the whole time.", "time"),
        ("The stock fell every day.", "time"),
        ("That drop hurt your money.", None),
    ],
)
def test_nothing_is_made_bigger_than_it_was(play: Play, more: str, why: str | None) -> None:
    review = play(6)
    cause = find_causes(review)[0]
    assert problem(f"{cause.text} {more}", review, cause) == why


def test_a_small_profit_is_still_a_profit(play: Play) -> None:
    """The player had mostly cash here, but made $265.32 with one stock."""
    review = play(11)
    cause = find_causes(review)[0]
    assert (cause.kind, review.total > 1_000_000) == ("cash", True)
    for text in ("So you did not make extra money.", "So you could not earn any profit."):
        assert problem(f"{cause.text} {text}", review, cause) == "profit"
        lost = review._replace(total=990_000)
        assert problem(f"{cause.text} {text}", lost, cause) != "profit"
    assert problem(f"{cause.text} So you did not make enough money.", review, cause) is None


def test_a_wrong_last_sentence_is_left_out_only_if_two_stay(play: Play) -> None:
    review = play(1)
    name, cost = review.held[0].name, "$632.88"
    two = f"You had 95% of your money in {name}. That cost you {cost}."
    good = (f"{two} {about_the_end(review)}", "one_stock", None)
    assert answer(review, "one_stock", two) == good
    assert answer(review, "one_stock", f"{two} You should wait.") == good
    assert answer(review, "one_stock", f"{two} That cost you $1.00. Buy Tesla.") == good
    assert answer(review, "one_stock", two.replace(cost, "$1.00"))[2] == "number"
    assert answer(review, "one_stock", f"You should wait. {two}")[2] == "word"


def test_a_so_at_the_end_is_cut(play: Play) -> None:
    review = play(17)
    text = f"{won(review)}, but 3 bots had more money"
    whole = answer(review, "bots_better", f"{text}.")
    assert whole[2] is None
    assert answer(review, "bots_better", f"{text}, so you were not ahead of enough bots.") == whole


def test_the_bots_are_counted_right(play: Play) -> None:
    """2 bots were needed, 1 was beaten and there are 4. Only 3 had more money."""
    review = play(17)
    for count in (1, 2, 4):
        text = f"{won(review)}, but {count} bots had more money."
        assert answer(review, "bots_better", text)[2] == "missing"


def test_the_same_money_is_not_ahead(play: Play) -> None:
    text = "You had the same money as a bot. That is not ahead."
    shown, _, wrong = answer(play(15), "same_money", text)
    assert (shown.startswith(text), wrong) == (True, None)
    more = f"{text} You were behind."
    assert answer(play(15), "same_money", more) == answer(play(15), "same_money", text)


def test_only_the_wrong_answer_takes_a_life(play: Play) -> None:
    review = play(19)
    assert about_the_end(review) == "The wrong answer took your last life."
    assert about_the_end(review._replace(last_life=False)) == "The wrong answer cost you a life."
    assert "life" not in find_causes(review)[0].text


def test_the_ai_knows_what_comes_after_its_text(play: Play) -> None:
    review = play(6)
    line = f'The page itself says after your text: "{about_the_end(review)}"'
    assert line in told(review)


def test_our_own_end_is_right_by_the_old_rule_too(play: Play) -> None:
    """There a wrong answer cost a life that was not the last one, and it ended the level."""
    review = play(19)._replace(last_life=False)
    cause = find_causes(review)[0]
    text, _, wrong = answer(review, "joker", cause.text)
    assert (text, wrong) == (f"{cause.text} The wrong answer cost you a life.", None)
    lost = f"{cause.text} The loss of $408.87 cost you a life."
    assert problem(lost, review, cause) == "life"
