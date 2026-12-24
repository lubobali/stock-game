"""The game in a real browser, on a phone and on a computer."""

from collections.abc import Callable, Iterator

import psycopg
import pytest
from axe_playwright_python.sync_playwright import Axe
from made_up_market import NAMES, made_up_round
from playwright.sync_api import Browser, Page, expect
from stock_engine.play import Order, play_round

from stock_app.game import Games, Position

PHONE, SMALL_PHONE, COMPUTER = (390, 844), (320, 568), (1280, 800)
WIDER = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
Open = Callable[[tuple[int, int]], Page]


@pytest.fixture
def open_game(browser: Browser, address: str) -> Iterator[Open]:
    """Opens the page in this size. At the end there must be no error in the browser."""
    pages, errors = [], []

    def open_page(size: tuple[int, int] = PHONE) -> Page:
        page = browser.new_page(viewport={"width": size[0], "height": size[1]})
        page.set_default_timeout(5_000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(address)
        pages.append(page)
        return page

    yield open_page
    for page in pages:
        page.close()
    assert errors == []


def click(page: Page, name: str) -> None:
    page.get_by_role("button", name=name).click()


def on_day(page: Page, day: int) -> None:
    expect(page.locator("#screen .money")).to_contain_text(f"Day {day} of 30")


def order(page: Page, stock: str, side: str, shares: int | str) -> None:
    """`shares` is a number, or the button "Half" or "Max"."""
    page.locator(".row", has_text=stock).click()
    page.get_by_role("button", name=side, exact=True).click()
    if isinstance(shares, str):
        page.get_by_role("button", name=shares, exact=True).click()
    else:
        page.get_by_label("How many shares").fill(str(shares))
    click(page, f"OK, {side.lower()}")


def start(page: Page) -> None:
    click(page, "Play level 1")
    on_day(page, 1)


def me(games: Games) -> Position:
    now = games.position("me")
    assert now is not None
    return now


@pytest.mark.parametrize("size", [PHONE, COMPUTER])
def test_a_complete_level(open_game: Open, games: Games, size: tuple[int, int]) -> None:
    page = open_game(size)
    start(page)
    order(page, NAMES[0], "Buy", 40)
    order(page, NAMES[1], "Buy", 30)
    click(page, "Next day")
    on_day(page, 2)
    order(page, NAMES[0], "Sell", 15)
    click(page, "Next day")
    for day in (3, 8, 13, 18, 23):
        on_day(page, day)
        assert page.evaluate(WIDER) <= 0
        expect(page.locator("#total")).to_have_text(f"${me(games).total / 100:,.2f}")
        click(page, "Skip 5 days")
    on_day(page, 28)
    click(page, "Skip 2 days")
    expect(page.get_by_text("Level 1 is finished.")).to_be_visible()
    expect(page.get_by_role("button", name="Play level 2")).to_be_visible()
    moves = [[Order("A", "buy", 40), Order("B", "buy", 30)], [Order("A", "sell", 15)]]
    assert me(games).days == play_round(made_up_round(1), [*moves, *[[]] * 27])


def test_orders_wait_until_next_day(open_game: Open, games: Games) -> None:
    page = open_game()
    start(page)
    order(page, NAMES[0], "Buy", 10)
    expect(page.locator("#draft")).to_have_text('1 order waits for "Next day". Not saved yet.')
    expect(page.locator(".row", has_text=NAMES[0])).to_contain_text("Buy 10 today")
    expect(page.get_by_role("button", name="Skip 5 days")).to_be_disabled()
    assert me(games).day == 1
    page.locator(".row", has_text=NAMES[0]).click()
    expect(page.get_by_label("How many shares")).to_have_value("10")
    click(page, "Take this order back")
    expect(page.locator("#draft")).to_have_count(0)
    expect(page.get_by_role("button", name="Skip 5 days")).to_be_enabled()


def test_max_uses_the_money_of_todays_sells(open_game: Open, games: Games) -> None:
    page = open_game()
    start(page)
    order(page, NAMES[0], "Buy", "Max")
    click(page, "Next day")
    on_day(page, 2)
    order(page, NAMES[0], "Sell", "Half")
    order(page, NAMES[1], "Buy", 5)
    order(page, NAMES[2], "Buy", "Max")
    prices, before = made_up_round(1).prices_on(2), me(games).portfolio
    sold = before.shares("A") // 2
    cash = before.cash + sold * prices["A"] - 5 * prices["B"]
    click(page, "Next day")
    on_day(page, 3)
    assert me(games).portfolio.shares("A") == before.shares("A") - sold
    assert me(games).portfolio.shares("C") == cash // prices["C"]


def test_a_buy_without_its_sell_can_not_be_sent(open_game: Open) -> None:
    page = open_game()
    start(page)
    order(page, NAMES[0], "Buy", "Max")
    click(page, "Next day")
    on_day(page, 2)
    order(page, NAMES[0], "Sell", "Max")
    order(page, NAMES[1], "Buy", "Max")
    page.locator(".row", has_text=NAMES[0]).click()
    click(page, "Take this order back")
    expect(page.locator("#draft")).to_contain_text("more than you have")
    expect(page.get_by_role("button", name="Next day")).to_be_disabled()


@pytest.mark.parametrize("text", ["", "0", "-5", "1.5", "abc", "1e3", "999999999"])
def test_a_wrong_number_of_shares_is_never_taken(open_game: Open, text: str) -> None:
    page = open_game()
    start(page)
    page.locator(".row", has_text=NAMES[0]).click()
    page.get_by_label("How many shares").fill(text)
    expect(page.get_by_role("button", name="OK, buy")).to_be_disabled()


def test_every_clue_has_an_explanation(open_game: Open) -> None:
    page = open_game()
    start(page)
    page.locator(".row", has_text=NAMES[0]).click()
    clues = page.locator(".clues li")
    expect(clues).to_have_count(4)
    for clue in clues.all():
        line = clue.locator(".tip")
        expect(line).to_be_hidden()
        clue.get_by_role("button").click()
        expect(line).to_be_visible()


def test_the_keyboard_is_enough(open_game: Open) -> None:
    page = open_game()
    start(page)
    page.locator(".row").first.focus()
    page.keyboard.press("Enter")
    page.locator("svg.big").focus()
    page.keyboard.press("Home")
    expect(page.locator(".read")).to_contain_text("30 days before day 1: $")
    page.keyboard.press("End")
    expect(page.locator(".read")).to_contain_text("Day 1: $")
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).to_be_hidden()


def test_everybody_can_use_it(open_game: Open) -> None:
    """Contrast, names for screen readers, and every button is big enough for a finger."""
    page = open_game()

    def check() -> None:
        found = Axe().run(page)
        assert found.violations_count == 0, found.generate_report()
        for button in page.locator("button:visible").all():
            box = button.bounding_box()
            assert box is not None
            assert min(box["width"], box["height"]) >= 44, button.inner_text()

    expect(page.get_by_role("button", name="Play level 1")).to_be_visible()
    check()
    start(page)
    check()
    page.locator(".row", has_text=NAMES[0]).click()
    check()


def test_long_names_and_five_orders_fit_on_a_small_phone(
    open_game: Open, market: psycopg.Connection
) -> None:
    name = "International <b>Consolidated</b> Holdings & Manufacturing Corporation"
    market.execute("UPDATE market.levels SET name = %s || ' ' || slot", [name])
    page = open_game(SMALL_PHONE)
    start(page)
    for slot in "ABCDE":
        order(page, f"{name} {slot}", "Buy", 1)
    assert page.evaluate(WIDER) <= 0
    expect(page.locator("#draft")).to_contain_text("5 orders wait")
    page.locator(".row").last.click()
    assert page.evaluate("document.querySelector('dialog').scrollWidth <= innerWidth")
    click(page, "OK, buy")
    expect(page.locator("dialog")).to_be_hidden()


def test_an_old_tab_gets_the_real_day(open_game: Open, games: Games) -> None:
    old, new = open_game(), open_game()
    start(old)
    new.reload()
    click(new, "Skip 5 days")
    on_day(new, 6)
    click(old, "Next day")
    on_day(old, 6)
    expect(old.locator("#message")).to_contain_text("maybe in another tab")
    assert me(games).day == 6


def test_a_lost_answer_never_plays_a_day_twice(open_game: Open, games: Games) -> None:
    page = open_game()
    start(page)

    def lose_the_answer(route) -> None:  # noqa: ANN001
        route.fetch()
        route.abort()

    page.route("**/api/play", lose_the_answer)
    click(page, "Next day")
    expect(page.locator("#message")).to_contain_text("Your saved days are safe")
    click(page, "Try again")
    on_day(page, 2)
    assert me(games).day == 2


def test_it_always_says_that_it_is_a_game(open_game: Open) -> None:
    page = open_game()
    for _ in range(2):
        expect(page.get_by_text("Just a game. No real money.")).to_be_visible()
        expect(page.get_by_text("Not financial advice.")).to_be_visible()
        if page.get_by_role("button", name="Play level 1").is_visible():
            start(page)


def test_every_ai_has_its_logo(open_game: Open) -> None:
    page = open_game()
    logos = page.locator(".chip img")
    expect(logos).to_have_count(4)
    for logo in logos.all():
        expect(logo).to_have_js_property("complete", True)
        assert logo.evaluate("logo => logo.naturalWidth") > 0


@pytest.mark.parametrize("width", [320, 390, 1280, 1840])
def test_no_two_light_bulbs_touch(open_game: Open, width: int) -> None:
    page = open_game()
    page.set_viewport_size({"width": width, "height": 1000})
    page.wait_for_function(
        """() => {
          const line = document.querySelector(".bulbs rect");
          const gap = parseFloat(getComputedStyle(line).strokeDasharray.split(",")[1]);
          const bulbs = line.getTotalLength() / gap;
          return gap > 15 && Math.abs(bulbs - Math.round(bulbs)) < 0.02;
        }""",
        timeout=3000,
    )


# What is left of the screen of a real iPhone, between the bars of the browser
IPHONE_LARGE, IPHONE = (428, 733), (390, 660)


@pytest.mark.parametrize(
    ("size", "at_least"), [(IPHONE_LARGE, 1.0), (COMPUTER, 1.0), (IPHONE, 0.4)]
)
def test_nobody_overlooks_the_fifth_stock(
    open_game: Open, size: tuple[int, int], at_least: float
) -> None:
    page = open_game(size)
    start(page)
    row, bar = page.locator(".row").nth(4).bounding_box(), page.locator("#buttons").bounding_box()
    assert row
    assert bar
    assert (bar["y"] - row["y"]) / row["height"] >= at_least


@pytest.mark.parametrize("size", [IPHONE_LARGE, IPHONE, COMPUTER])
def test_an_open_stock_fits_without_scrolling(open_game: Open, size: tuple[int, int]) -> None:
    page = open_game(size)
    start(page)
    page.locator(".row").nth(1).click()
    ok = page.locator("form > .go").bounding_box()
    assert ok
    assert ok["y"] + ok["height"] <= size[1]
    page.mouse.move(size[0] / 2, 300)
    page.mouse.wheel(0, 400)
    page.wait_for_timeout(200)
    assert page.evaluate("scrollY") == 0, "The page behind the open stock must stand still"
    expect(page.locator("#stock-name")).to_be_focused()
