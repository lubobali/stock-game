"""The Joker's question in a real browser. Here nobody answers by himself."""

from itertools import product
from types import SimpleNamespace

import psycopg
import pytest
from axe_playwright_python.sync_playwright import Axe
from clicks import (
    COMPUTER,
    IPHONE,
    PHONE,
    SMALL_PHONE,
    Open,
    click,
    in_order,
    me,
    on_day,
    order,
)
from made_up_market import NAMES
from playwright.sync_api import Page, expect
from psycopg_pool import ConnectionPool
from stock_engine.play import Order

from stock_app.game import Games
from stock_app.joker import show_question
from stock_app.question import Clue, answer_of

FITS = """() => document.documentElement.scrollWidth <= innerWidth
    && [...document.querySelectorAll(".card, .row, .go, .helpbox")]
        .every((box) => box.scrollWidth <= box.clientWidth + 1)"""


@pytest.fixture
def site(games: Games, pool: ConnectionPool) -> Games:
    return Games(pool, in_order)


def right(games: Games) -> str:
    question = me(games).question
    assert question
    return NAMES["ABCDE".index(question.answer)]


def box(page: Page) -> object:
    return page.get_by_role("region", name="The Joker's question")


def tap(page: Page, name: str) -> None:
    page.locator(".row.answer", has_text=name).click()


def answer(page: Page, name: str) -> None:
    tap(page, name)
    click(page, f"Answer: {name}")


def test_the_question_comes_first_and_then_the_level_goes_on(open_game: Open, games: Games) -> None:
    page = open_game(IPHONE)
    click(page, "Play level 1")
    on_day(page, 1)
    expect(box(page)).to_contain_text("Which stock is the closest to its yearly high?")
    expect(page.locator(".row.answer")).to_have_count(5)
    for text in ("$10,000.00", "Cash $10,000.00", "In stocks $0.00"):
        expect(page.locator("#screen .money")).to_contain_text(text)
    expect(page.locator(".goalline")).to_contain_text("be ahead of 1 bot on day 30")
    for name in ("Next day", "Skip"):
        expect(page.get_by_role("button", name=name)).to_have_count(0)
    page.reload()
    expect(box(page)).to_be_visible()
    good = right(games)
    answer(page, good)
    told = page.get_by_role("region", name=f"Right! It is {good}.")
    expect(told).to_contain_text(f"{good} is the closest to its yearly high.")
    expect(page.locator(".row")).to_have_count(0)
    click(page, "Now trade")
    order(page, NAMES[0], "Buy", 10)
    click(page, "Next day")
    on_day(page, 2)
    click(page, "Skip 5 days")
    on_day(page, 7)
    click(page, "Skip 4 days")
    on_day(page, 11)
    expect(box(page)).to_be_visible()


def test_a_wrong_answer_breaks_a_heart_and_shows_the_right_one(
    open_game: Open, games: Games
) -> None:
    page = open_game(IPHONE)
    click(page, "Play level 1")
    expect(box(page)).to_be_visible()
    good = right(games)
    bad = next(name for name in NAMES if name != good)
    answer(page, bad)
    expect(page.locator(".breaking")).to_contain_text("Your answer to the Joker was wrong.")
    page.locator(".breaking").click()
    why = page.get_by_role("region", name="Why you lost a life")
    expect(why.locator(".fact").first).to_contain_text(good)
    expect(why.locator(".fact").last).to_contain_text(bad)
    expect(page.locator("#screen .lives").first).to_have_accessible_name("2 of 3 lives")
    click(page, "Try level 1 again")
    on_day(page, 1)
    expect(box(page)).to_be_visible()


def test_the_question_about_my_stocks_shows_dollars(open_game: Open, games: Games) -> None:
    games.start("me", 1)
    games.play("me", 1, 1, [Order(slot, "buy", 9) for slot in "ACE"])
    for day in (2, 7, 11):
        games.skip("me", 1, day)
    page = open_game(IPHONE)
    click(page, "Continue level 1") if page.get_by_role("button", name="Continue").count() else None
    click(page, "Skip 5 days")
    on_day(page, 21)
    expect(box(page)).to_contain_text("Which of your stocks")
    money = page.locator(".row.answer .number")
    expect(money.nth(0)).to_contain_text("$")
    expect(money.nth(1)).to_contain_text("No shares")


def test_the_first_tap_only_chooses(open_game: Open, games: Games) -> None:
    page = open_game(IPHONE)
    click(page, "Play level 1")
    waiting = page.get_by_role("button", name="Tap a stock to answer")
    expect(waiting).to_be_disabled()
    for name in NAMES[:3]:
        tap(page, name)
        expect(page.locator(".row.answer[aria-pressed='true']")).to_contain_text(name)
        expect(page.locator(".row.answer[aria-pressed='true']")).to_be_focused()
        expect(page.get_by_role("button", name=f"Answer: {name}")).to_be_enabled()
    question = me(games).question
    assert question  # Nothing was sent.
    page.reload()
    expect(waiting).to_be_disabled()


def test_a_keyboard_is_enough(open_game: Open, games: Games) -> None:
    page = open_game(COMPUTER)
    click(page, "Play level 1")
    expect(box(page)).to_be_visible()
    good = right(games)
    page.locator(".row.answer", has_text=good).focus()
    page.keyboard.press("Enter")
    page.get_by_role("button", name=f"Answer: {good}").focus()
    page.keyboard.press("Enter")
    expect(page.get_by_text(f"Right! It is {good}.")).to_be_visible()


def test_after_a_reload_the_player_can_trade(open_game: Open, games: Games) -> None:
    page = open_game(IPHONE)
    click(page, "Play level 1")
    expect(box(page)).to_be_visible()
    answer(page, right(games))
    expect(page.get_by_role("button", name="Now trade")).to_be_visible()
    page.reload()
    expect(page.get_by_role("button", name="Next day")).to_be_visible()


def test_the_help_opens_and_closes(open_game: Open) -> None:
    page = open_game(IPHONE)
    click(page, "Play level 1")
    button = page.get_by_role("button", name="Help me solve it")
    expect(button).to_have_attribute("aria-expanded", "false")
    helped = page.locator(".helpbox")
    expect(helped).to_be_hidden()
    button.click()
    expect(helped).to_contain_text("Below its high: how far the price is below its highest price")
    expect(helped).to_contain_text("An example with made-up numbers")
    expect(helped).to_contain_text("1. Which stock is the closest to its yearly high? B.")
    for name in NAMES:
        expect(helped).not_to_contain_text(name)
    tap(page, NAMES[0])
    expect(helped).to_be_visible()  # Still open
    button.click()
    expect(helped).to_be_hidden()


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


def test_the_page_shows_the_numbers_of_the_server(open_game: Open, games: Games) -> None:
    page = open_game(IPHONE)
    click(page, "Play level 1")
    expect(box(page)).to_be_visible()
    now = me(games)
    with games._pool.connection() as connection:
        asked = show_question(connection, now)
    assert asked
    assert [clue.number for clue in asked.clues] == ["high"]
    rows = page.locator(".row.answer").all_inner_texts()
    prices = now.round.prices_on(1)
    for slot, text in zip("ABCDE", rows, strict=True):
        [high] = asked.numbers[slot]
        assert high is not None
        assert text.split("\n")[1:] == [
            "Below its high",
            f"{high / 10:.1f}%",
            f"${prices[slot] / 100:.2f}",
        ]


def test_every_question_starts_fresh(open_game: Open, games: Games) -> None:
    """On day 11 no stock is chosen, and the help is closed again."""
    page = open_game(IPHONE)
    click(page, "Play level 1")
    click(page, "Help me solve it")
    answer(page, right(games))
    click(page, "Now trade")
    click(page, "Skip 5 days")
    on_day(page, 6)
    click(page, "Skip 5 days")
    on_day(page, 11)
    expect(page.get_by_role("button", name="Tap a stock to answer")).to_be_disabled()
    expect(page.locator(".row.answer[aria-pressed='true']")).to_have_count(0)
    expect(page.locator(".helpbox")).to_be_hidden()


def test_an_answer_in_another_window_wins(open_game: Open, games: Games) -> None:
    one, two = open_game(IPHONE), open_game(IPHONE)
    click(one, "Play level 1")
    expect(box(one)).to_be_visible()
    two.reload()
    expect(box(two)).to_be_visible()
    good = right(games)
    answer(one, good)
    expect(one.get_by_text(f"Right! It is {good}.")).to_be_visible()
    answer(two, next(name for name in NAMES if name != good))
    expect(two.get_by_text("The game already moved on")).to_be_visible()
    expect(two.get_by_role("button", name="Next day")).to_be_visible()  # Nobody says "Right!".
    expect(two.locator("#screen .lives").first).to_have_accessible_name("3 of 3 lives")


def test_a_game_of_older_rules_makes_room_for_a_new_one(
    open_game: Open, games: Games, market: psycopg.Connection
) -> None:
    games.start("me", 1)
    market.execute("DELETE FROM game.questions")
    market.execute("UPDATE game.level_starts SET rules = 1")
    page = open_game(IPHONE)
    expect(page.get_by_text("The game has new rules")).to_be_visible()
    click(page, "New game")
    expect(box(page)).to_be_visible()


@pytest.mark.parametrize("font", ["ui-rounded, system-ui", "Verdana, DejaVu Sans"])
@pytest.mark.parametrize("size", [SMALL_PHONE, IPHONE, COMPUTER])
def test_everything_fits(
    open_game: Open, market: psycopg.Connection, size: tuple[int, int], font: str
) -> None:
    long_name = "International Consolidated Holdings & Manufacturing"
    market.execute("UPDATE market.levels SET name = %s || ' ' || slot", [long_name])
    page = open_game(size)
    page.evaluate("font => { document.body.style.fontFamily = font }", font)
    click(page, "Play level 1")
    expect(box(page)).to_be_visible()
    assert page.evaluate(FITS)
    click(page, "Help me solve it")
    page.locator(".row.answer").first.click()
    assert page.evaluate(FITS)
    found = Axe().run(page)
    assert found.violations_count == 0, found.generate_report()
    for button in page.locator("button:visible:not(.home)").all():
        place = button.bounding_box()
        assert place
        assert min(place["width"], place["height"]) >= 44, button.inner_text()


def test_all_five_stocks_can_be_seen_with_the_question(open_game: Open) -> None:
    page = open_game(PHONE)
    click(page, "Play level 1")
    expect(page.locator(".row.answer").last).to_be_in_viewport()
    left = "() => new Set([...document.querySelectorAll('.number')].map((n) => n.offsetLeft)).size"
    assert page.evaluate(left) == 1  # The numbers are exactly under each other.
