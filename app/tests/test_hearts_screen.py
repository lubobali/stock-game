"""Hearts, the danger line and the live warnings, in a real browser."""

import psycopg
import pytest
from axe_playwright_python.sync_playwright import Axe
from clicks import COMPUTER, IPHONE, SMALL_PHONE, Open, click, on_day, order
from made_up_market import NAMES
from playwright.sync_api import Browser, Page, expect
from stock_engine.play import Order
from test_danger_line import price
from test_hearts import bots

from stock_app.game import Games
from stock_app.rules import DANGER_LINE

FONTS = ["ui-rounded, system-ui", "Verdana, DejaVu Sans"]
FITS = """() => document.documentElement.scrollWidth <= innerWidth
    && [...document.querySelectorAll(".money, .card, .pop, .say")]
        .every((box) => box.scrollWidth <= box.clientWidth + 1)"""

# The lines of the money box are under each other, and none covers the next one.
APART = """() => {
    const lines = [...document.querySelector(".money").children].filter((line) => !line.hidden);
    return lines.every((line, n) => {
        const all = "b, strong, span:not(.asks, .ask span), .part, .heart";
        const inside = [...line.querySelectorAll(all)];
        const end = Math.max(...inside.map((one) => one.getBoundingClientRect().bottom));
        return n === lines.length - 1 || end <= lines[n + 1].getBoundingClientRect().top + 3;
    });
}"""


@pytest.fixture
def share(games: Games, market: psycopg.Connection) -> None:
    """One share of A costs all the money. It is close on days 3 and 4, and falls on day 6."""
    for day, cents in ((1, 1_000_000), (3, 962_015), (5, 990_000), (6, DANGER_LINE - 1)):
        price(market, day, cents)
    games.start("me", 1)
    games.play("me", 1, 1, [Order("A", "buy", 1)])


def hearts(page: Page, left: int) -> None:
    shown = page.locator("#screen .hearts").first
    expect(shown).to_have_accessible_name(f"{left} of 3 hearts")
    expect(shown.locator(".heart:not(.gone)")).to_have_count(left)
    expect(shown.locator(".heart.gone")).to_have_count(3 - left)


def test_a_new_level_shows_the_hearts_and_the_line(open_game: Open) -> None:
    page = open_game()
    click(page, "Play level 1")
    on_day(page, 1)
    hearts(page, 3)
    expect(page.locator(".danger")).to_contain_text("$500.00 above the danger line")
    expect(page.locator(".danger")).to_contain_text("$9,500")
    expect(page.locator("#alerts")).to_be_empty()
    page.get_by_role("button", name='What is "Hearts"?').click()
    expect(page.get_by_text("beat at least 2 AI bots")).to_be_visible()


def test_the_warning_comes_once_when_it_gets_close(share: None, open_game: Open) -> None:
    page = open_game()
    on_day(page, 2)
    expect(page.locator("#alerts")).to_be_empty()
    click(page, "Next day")
    on_day(page, 3)
    warning = page.locator(".pop")
    expect(warning).to_contain_text("Danger! Only $120.15 left")
    expect(page.locator(".danger.near")).to_contain_text("only $120.15 left")
    warning.click()
    expect(page.locator("#alerts")).to_be_empty()
    click(page, "Next day")
    on_day(page, 4)
    expect(page.locator(".danger.near")).to_be_visible()
    expect(page.locator("#alerts")).to_be_empty()
    click(page, "Next day")
    on_day(page, 5)
    expect(page.locator(".danger.near")).to_have_count(0)


def test_the_warning_never_covers_the_buttons(share: None, open_game: Open) -> None:
    page = open_game(COMPUTER)
    click(page, "Next day")
    page.wait_for_timeout(600)
    pop = page.locator(".pop").bounding_box()
    bar = page.locator(".buttons").last.bounding_box()
    assert pop
    assert bar
    assert pop["y"] + pop["height"] <= bar["y"]


def test_the_warning_goes_away_by_itself(share: None, open_game: Open) -> None:
    page = open_game()
    click(page, "Next day")
    expect(page.locator(".pop")).to_be_visible()
    expect(page.locator("#alerts")).to_be_empty(timeout=7_000)


def test_the_heart_breaks_and_the_page_says_why(share: None, open_game: Open) -> None:
    page = open_game()
    click(page, "Skip 5 days")
    expect(page.locator(".breaking")).to_contain_text("You lost a heart")
    expect(page.locator(".breaking")).to_contain_text("Your money fell below $9,500.")
    page.locator(".breaking").click()
    expect(page.locator("#alerts")).to_be_empty()
    hearts(page, 2)
    why = page.get_by_role("region", name="Why you lost a heart")
    for text in ("Day 6, your money", "$9,499.99", "$9,500.00", f"Cost you the most: {NAMES[0]}"):
        expect(why).to_contain_text(text)
    expect(page.get_by_text("Level 1 was stopped on day 6")).to_be_visible()
    click(page, "Play level 2")
    on_day(page, 1)
    hearts(page, 2)


def finish(games: Games, level: int, first: int = 1) -> None:
    if first == 1:
        games.start("me", level)
    for day in range(first, 30, 5):
        games.skip("me", level, day)


@pytest.mark.cash_is_fine
def test_a_missed_goal_says_what_the_goal_is(
    games: Games, market: psycopg.Connection, open_game: Open
) -> None:
    bots(market, 1_100_000, 1_100_000, 1_100_000, 1)
    games.start("me", 1)
    for day in range(1, 25, 5):
        games.skip("me", 1, day)
    page = open_game()
    click(page, "Skip 4 days")
    expect(page.locator(".breaking")).to_contain_text("You did not reach the goal.")
    page.locator(".breaking").click()
    why = page.get_by_role("region", name="Why you lost a heart")
    expect(why).to_contain_text(
        "The goal: end with at least $100 profit, or beat at least 2 AI bots"
    )
    expect(why).to_contain_text("1 of 4")
    expect(why).not_to_contain_text("Cost you the most")


@pytest.mark.cash_is_fine
def test_a_reached_goal_breaks_nothing(open_game: Open, games: Games) -> None:
    games.start("me", 1)
    for day in range(1, 25, 5):
        games.skip("me", 1, day)
    page = open_game()
    click(page, "Skip 4 days")
    expect(page.get_by_text("Goal reached. You keep your heart.")).to_be_visible()
    expect(page.locator("#alerts")).to_be_empty()
    hearts(page, 3)


def to_day_24(games: Games) -> None:
    games.start("me", 1)
    for day in (1, 6, 11, 16):
        games.skip("me", 1, day)
    for day in (21, 22, 23):
        games.play("me", 1, day, [])


@pytest.mark.cash_is_fine
def test_five_days_left_with_the_goal(
    games: Games, market: psycopg.Connection, open_game: Open
) -> None:
    for day in (24, 25):
        bots(market, *[900_000] * 4, day=day)
    to_day_24(games)
    page = open_game()
    click(page, "Next day")
    on_day(page, 25)
    expect(page.locator("#alerts")).to_be_empty()


@pytest.mark.cash_is_fine
def test_five_days_left_without_the_goal(
    games: Games, market: psycopg.Connection, open_game: Open
) -> None:
    for day in (24, 25, 26):
        bots(market, *[1_100_000] * 4, day=day)
    to_day_24(games)
    page = open_game()
    on_day(page, 24)
    click(page, "Next day")
    expect(page.locator(".pop")).to_contain_text("Only 5 days left")
    page.locator(".pop").click()
    click(page, "Next day")
    on_day(page, 26)
    expect(page.locator("#alerts")).to_be_empty()


def without_timer(page: Page) -> Page:
    """Nothing closes by itself now, so an old warning can't go away by luck during a test."""
    page.evaluate("window.setTimeout = () => 0")
    return page


@pytest.mark.parametrize("button", ["Next day", "Skip 5 days"])
def test_a_new_day_closes_the_old_warning(
    market: psycopg.Connection, share: None, open_game: Open, button: str
) -> None:
    price(market, 6, 990_000)
    page = without_timer(open_game())
    click(page, "Next day")
    expect(page.locator(".pop")).to_contain_text("Only $120.15 left")
    click(page, button)
    on_day(page, 4 if button == "Next day" else 8)
    expect(page.locator("#alerts")).to_be_empty()


def test_a_new_warning_takes_the_place_of_the_old_one(
    market: psycopg.Connection, share: None, open_game: Open
) -> None:
    price(market, 4, 990_000)
    price(market, 5, 951_000)
    page = without_timer(open_game())
    click(page, "Next day")
    expect(page.locator(".pop")).to_contain_text("Only $120.15 left")
    click(page, "Next day")
    on_day(page, 4)
    click(page, "Next day")
    expect(page.locator(".pop")).to_have_count(1)
    expect(page.locator(".pop")).to_contain_text("Only $10.00 left")


@pytest.mark.cash_is_fine
def test_no_warning_stays_when_the_level_ends_well(
    games: Games, market: psycopg.Connection, open_game: Open
) -> None:
    bots(market, *[1_100_000] * 4, day=25)
    to_day_24(games)
    page = without_timer(open_game())
    click(page, "Next day")
    expect(page.locator(".pop")).to_contain_text("Only 5 days left")
    click(page, "Skip 5 days")
    expect(page.get_by_text("Goal reached. You keep your heart.")).to_be_visible()
    expect(page.locator("#alerts")).to_be_empty()


def test_the_warning_stays_on_its_own_day(share: None, open_game: Open) -> None:
    page = without_timer(open_game())
    click(page, "Next day")
    order(page, NAMES[0], "Sell", 1)
    expect(page.locator("#draft")).to_contain_text("1 order waits")
    expect(page.locator(".pop")).to_contain_text("Only $120.15 left")


@pytest.mark.cash_is_fine
def test_the_last_heart_is_announced(
    games: Games, market: psycopg.Connection, open_game: Open
) -> None:
    for level in (1, 2):
        bots(market, *[1_100_000] * 4, level=level)
        finish(games, level)
    page = open_game()
    click(page, "Play level 3")
    expect(page.locator(".pop")).to_contain_text("This is your last heart!")
    hearts(page, 1)


@pytest.mark.parametrize("font", FONTS)
@pytest.mark.parametrize("size", [SMALL_PHONE, IPHONE, COMPUTER])
def test_everything_fits_and_can_be_used(
    share: None, open_game: Open, market: psycopg.Connection, size: tuple[int, int], font: str
) -> None:
    long_name = "International Consolidated Holdings & Manufacturing"
    market.execute("UPDATE market.levels SET name = %s || ' ' || slot", [long_name])
    page = open_game(size)
    page.evaluate("font => { document.body.style.fontFamily = font }", font)
    click(page, "Next day")
    pop = page.locator(".pop")
    expect(pop).to_be_visible()
    page.wait_for_timeout(600)
    assert page.evaluate(FITS)
    assert page.evaluate(APART)
    button = page.get_by_role("button", name="Next day").bounding_box()
    box = pop.bounding_box()
    assert button
    assert box
    assert box["y"] >= 0
    assert box["y"] + box["height"] <= button["y"], "The warning must not hide the buttons"
    pop.click()
    found = Axe().run(page)
    assert found.violations_count == 0, found.generate_report()
    click(page, "Skip 5 days")
    page.locator(".breaking").click()
    expect(page.locator(".lost")).to_be_visible()
    assert page.evaluate(FITS)
    found = Axe().run(page)
    assert found.violations_count == 0, found.generate_report()


def test_without_movement_the_words_are_the_same(
    share: None, browser: Browser, address: str
) -> None:
    page = browser.new_context(reduced_motion="reduce").new_page()
    page.goto(address)
    click(page, "Next day")
    expect(page.locator(".pop")).to_contain_text("Danger!")
    assert page.evaluate("document.getAnimations().length") == 0
    page.close()


def test_an_order_can_be_made_while_a_warning_is_there(share: None, open_game: Open) -> None:
    page = open_game()
    click(page, "Next day")
    expect(page.locator(".pop")).to_be_visible()
    order(page, NAMES[0], "Sell", 1)
    expect(page.locator("#draft")).to_contain_text("1 order waits")
