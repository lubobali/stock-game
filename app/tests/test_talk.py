"""The coach reads the whole lost level. Nothing wrong or from later comes to the player."""

from collections.abc import Callable

import psycopg
import pytest
from clicks import in_order
from fastapi.testclient import TestClient
from play_coach_case import CoachCase, play_coach_case, read_coach_cases
from psycopg_pool import ConnectionPool

from stock_app.ai import Ai, Message, Reply
from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.reasons import about_the_end, find_causes
from stock_app.review import Review, read_review
from stock_app.review_check import LONGEST, problem
from stock_app.rules import bots_to_beat
from stock_app.saves import ended_levels
from stock_app.talk import own_words, read_answer, told, write
from stock_app.web import create_app

Play = Callable[[int], Review]


@pytest.fixture
def games(pool: ConnectionPool, market: psycopg.Connection) -> Games:
    games = Games(pool, in_order)
    games.create_tables()
    return games


@pytest.fixture
def play(games: Games, market: psycopg.Connection) -> Play:
    return lambda number: review_of(games, market, read_coach_cases()[number - 1])


def review_of(games: Games, market: psycopg.Connection, case: CoachCase) -> Review:
    now = play_coach_case(games, market, case, "me")
    end = ended_levels(market, "me", now.game, now.step)[-1]
    return read_review(market, now, end.why, bots_to_beat(now.stage))


def check(review: Review, text: str) -> str | None:
    return problem(text, review, find_causes(review)[0])


GOOD = (
    "On day 1 you put 95% of your money into Harbor Coffee. Then Harbor Coffee fell 6.7%, and that"
    " cost you $632.88. Almost all of your money was in one stock, so your money fell below $9,500"
    " on day 13."
)
SOLD = (
    "You sold Northwind Energy on day 6. After that it rose 12.8%, but you had only cash. The bots"
    " had more money, so you did not reach the goal."
)
# What the AI says, and what our code adds.
EXPLAINED = "Almost all of your money was in one stock."
ADDED = " Your money fell below $9,500 on day 13."
JOKER = "On day 21 you said {given}, but the right answer was {right}. That took your last life."


def good(review: Review) -> str:
    return GOOD.replace("6.7%", f"{abs(review.held[0].moved) / 10:.1f}%")


def test_a_good_text(play: Play) -> None:
    review = play(1)
    assert check(review, good(review)) is None


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("$632.88", "$623.88", "number"),
        ("cost you", "made you", "number"),
        ("Harbor Coffee fell", "Harbor Coffee rose", "number"),
        ("day 1 ", "day 2 ", "day"),
        ("day 13", "day 14", "day"),
        ("into Harbor Coffee. Then Harbor Coffee", "into Bluebird Air. Then Harbor Coffee", "word"),
        ("$9,500", "$9,400", "number"),
        ("below $9,500", "below $632.88", "number"),
        ("95%", "59%", "missing"),
        ("Almost all", "All", None),
        ("so your money fell", "so you should wait, your money fell", "word"),
        ("so your money fell", "so you could sell, your money fell", "could"),
        ("so your money fell", "so tomorrow your money fell", "word"),
        ("so your money fell", "so the bots won and your money fell", "bots"),
        ("so your money fell", "so with no lives your money fell", "life"),
        ("Then Harbor Coffee fell", "It never fell", "not"),
        ("and that cost", "and that fell cost", "grammar"),
        ("Then Harbor Coffee fell", "On day 1 Harbor Coffee fell", "day"),
        ("and that cost", "it took a big part of your money and cost", "big"),
        ("one stock,", "one stock. <b>Hello</b>,", "form"),
        ("On day 1 you put", "On day 1 you sold", "day"),
        ("so your money fell", "so the loss was larger than the gain and it fell", None),
        ("so your money fell", "so the gain was larger than the loss and it fell", "larger"),
    ],
)
def test_changed_texts(play: Play, old: str, new: str, why: str | None) -> None:
    review = play(1)
    assert old in good(review)
    assert check(review, good(review).replace(old, new, 1)) == why


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("The bots had", "The bots invested and had", "bots"),
        ("The bots had more money", "The bots had 12.8% more money", "number"),
        ("sold Northwind Energy on day 6", "bought Northwind Energy on day 6", "day"),
        ("it rose 12.8%", "it fell 12.8%", "number"),
        ("you had only cash", "you never bought a stock", "never"),
        ("you had only cash", "most of your stocks fell", "most"),
    ],
)
def test_changed_texts_of_a_winner(play: Play, old: str, new: str, why: str | None) -> None:
    review = play(12)
    text = SOLD.replace("reach", "meet")
    assert check(review, text) is None
    assert old in text
    assert check(review, text.replace(old, new, 1)) == why


def test_a_number_of_another_stock(play: Play) -> None:
    """Every number is true, but only for its own stock."""
    review = play(3)
    first, second = review.held[:2]
    assert (first.moved, first.profit) != (second.moved, second.profit)

    def text(moved: int, profit: int) -> str:
        price = f"{'rose' if moved > 0 else 'fell'} {abs(moved) / 10:.1f}%"
        money = f"{'made' if profit > 0 else 'cost'} you ${abs(profit) / 100:,.2f}"
        return f"{first.name} {price}. {first.name} {money}."

    def read(moved: int, profit: int) -> str | None:
        main = find_causes(review)[0]._replace(must_say=[])
        return problem(text(moved, profit), review, main)

    assert read(first.moved, first.profit) is None
    assert read(second.moved, first.profit) == "number"
    assert read(first.moved, second.profit) == "number"


def test_only_the_answer_took_the_last_life(play: Play) -> None:
    review = play(19)
    last = review.missed[-1]
    text = JOKER.format(given=last.given, right=last.right)
    lost = f"The loss of $408.87 from {review.held[0].name} took your last life."
    assert check(review, text) is None
    assert check(review, f"{text} {lost}") == "life"


def test_a_stock_makes_money_and_not_the_other_way(play: Play) -> None:
    review = play(11)
    text = "You made Willow Foods $265.32. The bots had more money."
    main = find_causes(review)[1]._replace(must_say=[])
    assert problem(text, review, main) == "grammar"


def test_the_answers_to_the_joker_are_not_mixed_up(play: Play) -> None:
    review = play(18)
    last = review.missed[-1]
    names = {"given": last.given, "right": last.right}
    assert check(review, JOKER.format(**names)) is None
    assert check(review, JOKER.format(given=last.right, right=last.given)) == "answer"
    without_time = f"{JOKER.format(**names)} {last.given} fell 12.6%."
    assert check(review, without_time) == "number"
    assert check(review, without_time.replace("12.6%", "12.6% that month")) is None
    only_one = f"On day 21 you said {last.right}. That month {last.given} fell 12.6%."
    assert check(review, only_one) == "answer"


@pytest.mark.parametrize(
    "case",
    [*read_coach_cases(), *read_coach_cases(2), *read_coach_cases(3)],
    ids=lambda case: case.tests,
)
def test_our_own_words_pass_our_own_check(
    games: Games, market: psycopg.Connection, case: CoachCase
) -> None:
    """So they are true, and the check is not too strict. Every reason is tried, not only one."""
    review = review_of(games, market, case)
    for cause in find_causes(review):
        text = f"{cause.text} {about_the_end(review)}"
        assert problem(text, review, cause) is None, text
    assert own_words(review).startswith(find_causes(review)[0].text)
    assert len(own_words(review)) <= LONGEST


def test_the_ai_gets_nothing_from_later(
    play: Play, games: Games, market: psycopg.Connection
) -> None:
    """All prices and results after the end of the level change. The facts stay the same."""
    before = told(play(2))
    end = read_coach_cases()[1].ended
    now = games.position("me")
    market.execute("UPDATE market.level_prices SET cents = cents + 77 WHERE day > %s", [end])
    market.execute("UPDATE market.ai_days SET total = total + 77 WHERE day > %s", [end])
    market.execute("UPDATE market.ai_results SET total = total + 77")
    review = read_review(market, now, "danger", bots_to_beat(now.stage))
    assert told(review) == before
    assert "2020" not in before  # No date either


def test_the_same_money_is_not_more(games: Games, market: psycopg.Connection) -> None:
    review = review_of(games, market, read_coach_cases(2)[14])
    assert (review.ahead_of, review.behind) == (1, 1)


def test_only_the_bots_with_more_money_are_counted(play: Play) -> None:
    """Two bots were beaten here, so "the bots had more money" is not true for all of them."""
    review = play(17)
    assert (review.ahead_of, review.behind) == (1, 3)
    main = find_causes(review)[0]._replace(must_say=[])
    text = "You made $1,436.86, but {} bots had more money."
    assert problem(text.format("3"), review, main) is None
    assert problem(text.format("the"), review, main) == "bots"
    assert problem(f"{text.format('3')} The bots were ahead of you.", review, main) == "bots"
    assert "but 3 bots had more money." in own_words(review)
    assert "the bots had more money" not in told(review)


def test_the_order_does_not_tell_what_we_would_choose(play: Play) -> None:
    review = play(8)
    kinds = [cause.kind for cause in find_causes(review)]
    lines = [line for line in told(review).splitlines() if line[1:3] == ": "]
    assert len(lines) == len(kinds) > 2
    assert kinds != sorted(kinds)
    texts = {cause.kind: cause.text for cause in find_causes(review)}
    assert [line[3:] for line in lines] == [texts[kind] for kind in sorted(kinds)]


@pytest.mark.parametrize("answer", ["", "Hello", "Z: You lost.", "A", "A:", "1: You lost."])
def test_an_answer_without_a_reason_is_refused(play: Play, answer: str) -> None:
    assert read_answer(answer, play(1))[2] is not None


class MadeUpAi:
    def __init__(self, text: str | None) -> None:
        self.text, self.asked = text, []

    def ask(self, messages: list[Message], tools: list[Message] | None = None) -> Reply:
        self.asked.append(messages)
        if self.text is None:
            return Reply(None, "busy", 0)
        return Reply({"role": "assistant", "content": self.text}, None, 2)


@pytest.fixture
def client(pool: ConnectionPool, games: Games) -> Callable[..., TestClient]:
    return lambda ai: TestClient(create_app(Progress(pool), pool, games, "me", ai))


def test_the_ai_can_be_switched_off(
    play: Play, pool: ConnectionPool, games: Games, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("stock_app.api.COACH_AI", False)
    review, ai = play(1), MadeUpAi(None)
    page = TestClient(create_app(Progress(pool), pool, games, "me", ai))
    answer = page.post("/api/coach", json={"step": 1}).json()
    assert answer == {"text": own_words(review), "ai": False, "steps": []}
    assert ai.asked == []


def with_letter(review: Review) -> str:
    letter = next(line[0] for line in told(review).splitlines() if ": On day 1 you had 95%" in line)
    return f"{letter}: {explained(review)}"


def explained(review: Review) -> str:
    return f"{good(review).split(' Almost all')[0]} {EXPLAINED}"


def test_the_page_asks_once(
    play: Play, client: Callable[[Ai], TestClient], market: psycopg.Connection
) -> None:
    review = play(1)
    ai = MadeUpAi(with_letter(review))
    page = client(ai)
    for _ in range(3):
        answer = page.post("/api/coach", json={"step": 1}).json()
        assert answer == {"text": explained(review) + ADDED, "ai": True, "steps": []}
    assert len(ai.asked) == 1
    saved = market.execute("SELECT kind, day, problem, steps FROM game.ai_texts").fetchall()
    assert saved == [("coach", 13, None, ["one_stock"])]


@pytest.mark.parametrize("text", [None, "A: Buy Tesla!", ""])
def test_without_a_good_text_ours_comes(
    play: Play, client: Callable[[Ai], TestClient], text: str | None
) -> None:
    review = play(1)
    ai = MadeUpAi(text)
    page = client(ai)
    for _ in range(2):
        answer = page.post("/api/coach", json={"step": 1}).json()
        assert answer == {"text": own_words(review), "ai": False, "steps": []}
    assert len(ai.asked) == (1 if text is None else 2)  # One more try, and never a third one


@pytest.mark.parametrize(
    "change", ["answer = answer || ' You can count on a profit.'", "steps = '[]'"]
)
def test_an_old_text_must_pass_the_check_of_today(
    play: Play, client: Callable[[Ai], TestClient], market: psycopg.Connection, change: str
) -> None:
    """A text of the first coach has no reason with it, so it is not shown any more."""
    review = play(1)
    page = client(MadeUpAi(with_letter(review)))
    assert page.post("/api/coach", json={"step": 1}).json()["ai"]
    market.execute(f"UPDATE game.ai_texts SET {change}")
    answer = page.post("/api/coach", json={"step": 1}).json()
    assert answer == {"text": own_words(review), "ai": False, "steps": []}


class TriesAgain:
    """The first answer has a mistake, the second one is good."""

    def __init__(self, *answers: str, seconds: float = 1) -> None:
        self.answers, self.seconds, self.asked = list(answers), seconds, []

    def ask(self, messages: list[Message], tools: list[Message] | None = None) -> Reply:
        self.asked.append([*messages])
        answer = {"role": "assistant", "content": self.answers.pop(0)}
        return Reply(answer, None, self.seconds)


def test_the_ai_hears_its_mistake_and_tries_once_more(play: Play) -> None:
    review = play(1)
    bad = with_letter(review).replace("On day 1 you", "Honestly, on day 1 you")
    ai = TriesAgain(bad, with_letter(review))
    assert write(ai, review) == (explained(review) + ADDED, "one_stock", None, 2)
    assert "Do not use these words: honestly." in ai.asked[1][-1]["content"]
    assert ai.asked[1][:2] == ai.asked[0]


def test_the_ai_hears_what_is_missing(play: Play) -> None:
    review = play(1)
    ai = TriesAgain(with_letter(review).replace("95%", "Most", 1), with_letter(review))
    assert write(ai, review)[2] is None
    assert "must have all of these: Harbor Coffee, 95%." in ai.asked[1][-1]["content"]


def test_after_day_30_the_level_was_finished(play: Play) -> None:
    text = SOLD.replace("reach the goal", "finish the level")
    assert check(play(12), text) == "finish"


def test_two_mistakes_are_enough(play: Play) -> None:
    review = play(1)
    bad = with_letter(review).replace("$632.88", "$1.00")
    ai = TriesAgain(bad, bad)
    assert write(ai, review)[2] == "number"
    assert len(ai.asked) == 2


def test_after_a_slow_answer_nobody_waits_again(play: Play) -> None:
    review = play(1)
    ai = TriesAgain("A: Hello", seconds=3.5)
    assert write(ai, review)[2] is not None
    assert len(ai.asked) == 1
