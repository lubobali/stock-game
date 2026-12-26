"""The Joker's question in a real browser. Here nobody answers by himself."""

import psycopg
import pytest
from axe_playwright_python.sync_playwright import Axe
from clicks import COMPUTER, IPHONE, SMALL_PHONE, Open, click, in_order, me, on_day, order
from made_up_market import NAMES
from playwright.sync_api import Page, expect
from psycopg_pool import ConnectionPool
from stock_engine.play import Order

from stock_app.game import Games

pytestmark = pytest.mark.cash_is_fine

FITS = """() => document.documentElement.scrollWidth <= innerWidth
    && [...document.querySelectorAll(".card, .answers button")]
        .every((box) => box.scrollWidth <= box.clientWidth + 1)"""


@pytest.fixture
def site(games: Games, pool: ConnectionPool) -> Games:
    return Games(pool, 0, in_order)


def right(games: Games) -> str:
    question = me(games).question
    assert question
    return NAMES["ABCDE".index(question.answer)]


def box(page: Page) -> object:
    return page.get_by_role("region", name="The Joker's question")


def answer(page: Page, name: str) -> None:
    box(page).get_by_role("button", name=name).click()


def test_the_question_comes_first_and_then_the_level_goes_on(open_game: Open, games: Games) -> None:
    page = open_game(IPHONE)
    click(page, "Play level 1")
    on_day(page, 1)
    expect(box(page)).to_contain_text("Which stock is the closest to its yearly high?")
    expect(box(page).get_by_role("button")).to_have_count(5)
    for name in ("Next day", "Skip"):
        expect(page.get_by_role("button", name=name)).to_have_count(0)
    page.reload()
    expect(box(page)).to_be_visible()
    answer(page, right(games))
    expect(box(page)).to_have_count(0)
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
    why = page.get_by_role("region", name="Why you lost a heart")
    expect(why.locator(".fact").first).to_contain_text(good)
    expect(why.locator(".fact").last).to_contain_text(bad)
    expect(page.locator("#screen .hearts").first).to_have_accessible_name("2 of 3 hearts")
    click(page, "Play level 2")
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
    expect(box(page).get_by_role("button", name=NAMES[0])).to_contain_text("$")
    expect(box(page).get_by_role("button", name=NAMES[1])).to_contain_text("No shares")


def test_an_answer_in_another_window_wins(open_game: Open, games: Games) -> None:
    one, two = open_game(IPHONE), open_game(IPHONE)
    click(one, "Play level 1")
    expect(box(one)).to_be_visible()
    two.reload()
    expect(box(two)).to_be_visible()
    good = right(games)
    answer(one, good)
    expect(box(one)).to_have_count(0)
    answer(two, next(name for name in NAMES if name != good))
    expect(two.get_by_text("The game already moved on")).to_be_visible()
    expect(two.locator("#screen .hearts").first).to_have_accessible_name("3 of 3 hearts")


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
    found = Axe().run(page)
    assert found.violations_count == 0, found.generate_report()
