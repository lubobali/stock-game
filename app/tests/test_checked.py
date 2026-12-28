"""The check of every AI text. A wrong word costs nothing: then the page shows our own sentence."""

import pytest

from stock_app.checked import Fact, problem

FACTS = [
    Fact("Old Mill", "2.1%", -1, "week"),
    Fact("Old Mill", "0.9%", 0, "day"),
    Fact("Old Mill", "3.1%", 1, "after"),
    Fact("3M", "2.3%", -1, "week"),
    Fact("3M", "1.0%", 0, "day"),
]
DATE = "May 2018"
GOOD = (
    "Old Mill fell 2.1% that week, and 3M fell 2.3% this week."
    " Old Mill rose 3.1% in the 10 days after."
)


def check(text: str) -> str | None:
    return problem(text, FACTS, phrases=[DATE], must_tell=[FACTS[2]])


@pytest.mark.parametrize(
    "text",
    [
        GOOD,
        "In May 2018, Old Mill fell 2.1% that week. In the 10 days after, it rose 3.1%.",
        "Old Mill moved 0.9% on a normal day and fell 2.1% in a week."
        " 3M moves 1.0% on a normal day. Over the next ten days Old Mill rose 3.1%.",
        "3M\u2019s week looks similar: it fell 2.3%."
        " In the 10 trading days after, Old Mill rose 3.1%.",
    ],
)
def test_good_texts(text: str) -> None:
    assert check(text) is None


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("", "empty"),
        (GOOD.replace("3.1%", "3.2%"), "number"),
        (GOOD.replace("3.1%", "31%"), "number"),
        (GOOD.replace("rose 3.1%", "rose about three percent, 3.1%"), "word"),
        (GOOD.replace("rose", "fell"), "number"),
        (GOOD.replace("Old Mill fell", "Old Mill rose"), "number"),
        (GOOD.replace("rose", "did not rise"), "word"),
        (GOOD.replace("2.1%", "2.3%", 1), "number"),  # The number of the other stock
        (GOOD.replace("that week", "that month"), "number"),
        (GOOD.replace("in the 10 days after", "in the week after"), "number"),
        (GOOD.replace("10 days", "20 days"), "number"),
        (GOOD.replace("that week,", "in June 2018,"), "name"),
        (GOOD.replace("rose 3.1%", "rose"), "direction"),
        (
            GOOD.replace(" in the 10 days after", " in the 10 days after. It rose a lot"),
            "direction",
        ),
        (GOOD.replace(" in the 10 days after", ". It rose a lot"), "number"),
        (GOOD.replace("3.1%", "+3.1%"), "sign"),
        (GOOD.replace("fell 2.1%", "moved -2.1%"), "sign"),
        ("Old Mill fell 2.1%, like 3M now. In the 10 days after, it rose 3.1%.", "number"),
        (GOOD + " Tesla looks the same.", "name"),
        (GOOD + " So does Tesla.", "name"),
        (GOOD + " You should buy it.", "word"),
        (GOOD + " It will rise.", "word"),
        (GOOD + " It fell less than 3M.", "word"),
        (GOOD + " Now sell.", "word"),
        (GOOD + " 3M looks ready to climb.", "word"),
        (GOOD + " 3M climbs.", "direction"),
        ("Old Mill fell 2.1% that week, and 3M fell 2.3% this week.", "missing"),
        (GOOD.replace(" in the 10 days after", ""), "number"),
        ("It rose 3.1% in the 10 days after.", "number"),  # Which stock?
        ("Old Mill rose 3.1% in the 10 days after.\n\n**Good luck!**", "form"),
        ("<b>Old Mill</b> rose 3.1% in the 10 days after.", "form"),
        (" ".join([GOOD] * 3), "long"),
    ],
)
def test_bad_texts(text: str, why: str) -> None:
    assert check(text) == why


def test_every_number_has_its_own_time() -> None:
    facts = [
        *(Fact("Old Mill", "0.2%", 1, "day"), Fact("Old Mill", "23.0%", 0, "year")),
        *(Fact("3M", "0.2%", 1, "day"), Fact("3M", "0.6", 0, None)),
    ]
    high = "Old Mill rose 0.2% and was 23.0% below its highest price of a year"
    assert problem(f"{high}, and 3M rose 0.2%.", facts) is None
    assert problem(f"{high}, and 3M rose 0.2% today.", facts) is None
    assert problem(f"{high}, and 3M rose 0.2% this week.", facts) == "number"
    after = [*facts, Fact("3M", "4.6%", 1, "after")]
    for middle in ("; in the 10 days after,", ", and in the 10 days after"):
        text = f"3M was traded 0.6 times as much as usual{middle} 3M rose 4.6%."
        assert problem(text, after, must_tell=[after[-1]]) is None
    busy = "3M rose 0.2% today and was traded 0.6 times as much as usual"
    assert problem(f"{busy}, and Old Mill rose 0.2%.", facts) is None


def test_the_loss_belongs_to_the_name_before_it() -> None:
    facts = [Fact("Ford", "$315.28", -1, None), Fact("Ford", "2.6%", -1, "week")]
    said = {"phrases": ["you lost because"]}
    assert problem("Ford cost you $315.28. It fell 2.6% that week.", facts, **said) is None
    assert problem("You lost because Ford cost you $315.28.", facts, **said) is None
    assert problem("You lost because Ford $315.28 fell 2.6%.", facts, **said) == "number"
    assert problem("You lost with Ford $315.28, and it fell 2.6%.", facts) == "direction"
    assert problem("You bought Ford first, costing you $315.28.", facts) is None
    assert problem("You bought Ford for $315.28.", facts) == "number"


def test_a_name_inside_another_name() -> None:
    facts = [Fact("Ford", "1.0%", 1, "week"), Fact("Ford Credit", "2.0%", 1, "week")]
    assert problem("Ford Credit rose 2.0% that week. Ford rose 1.0% that week.", facts) is None
    assert problem("Ford Credit rose 1.0% that week.", facts) == "number"


def test_the_same_number_twice_needs_the_right_time() -> None:
    facts = [Fact("Old Mill", "2.0%", -1, "week"), Fact("Old Mill", "2.0%", 1, "after")]
    good = "Old Mill fell 2.0% that week. Old Mill rose 2.0% in the 10 days after."
    wrong = "Old Mill rose 2.0% that week. Old Mill fell 2.0% in the 10 days after."
    assert problem(good, facts) is None
    assert problem(wrong, facts) == "number"


@pytest.mark.parametrize(
    "bad",
    [
        "It is a sure winner.",
        "You can count on a profit.",
        "Your money is in good hands with it.",
        "3M is a great stock.",
        "Your turn to own it.",
        "This stock is ready.",
        "Now put all your money in 3M.",
    ],
)
def test_only_words_that_we_know_are_allowed(bad: str) -> None:
    """A list of bad words always misses one. So there is a list of the good ones."""
    assert check(f"{GOOD} {bad}") == "word"


@pytest.mark.parametrize(
    "bad",
    [
        "This is the right stock for you.",
        "Now is the right time.",
        "3M is the correct stock.",
        "Your money is in 3M.",
        "The bots bought 3M.",
        "That is a lot of money.",
        "You said 3M, and the right answer is now 3M.",
    ],
)
def test_a_sentence_without_a_checked_number_is_refused(bad: str) -> None:
    """Good words can also make advice. Only a few fixed sentences need no number."""
    assert check(f"{GOOD} {bad}") is not None


@pytest.mark.parametrize(
    "bad",
    [
        "3M fell 2.3% this week, so it is right for you.",
        "3M fell 2.3% this week, so now is the right time.",
        "3M fell 2.3% this week and it is the correct stock.",
        "3M fell 2.3% this week, and next is your moment.",
    ],
)
def test_a_number_does_not_make_advice_good(bad: str) -> None:
    assert check(f"{GOOD} {bad}") is not None


@pytest.mark.parametrize(
    "fine",
    [
        "You said 3M, but the right answer was Old Mill.",
        "You said 3M, right answer was Old Mill.",
        "You chose 3M but the correct stock was Old Mill.",
        "The old example is Old Mill in May 2018.",
    ],
)
def test_the_fixed_sentences_need_no_number(fine: str) -> None:
    assert check(f"{fine} {GOOD}") is None
