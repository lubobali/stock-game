"""One stock, opened: the long chart, the clues and the order, in a real browser."""

import psycopg
import pytest
from clicks import (
    COMPUTER,
    IPHONE,
    IPHONE_LARGE,
    SMALL_PHONE,
    Open,
    click,
    me,
    on_day,
    open_stock,
    order,
    start,
)
from made_up_market import HISTORY, NAMES, cents, date_of
from playwright.sync_api import Browser, expect
from stock_engine.play import Order

from stock_app.game import Games


def test_every_clue_says_what_it_can_tell(open_game: Open) -> None:
    page = open_game()
    start(page)
    open_stock(page)
    clues = page.locator(".clues li")
    expect(clues).to_have_count(3)
    for clue, name in zip(clues.all(), ("Price in the last year", "Activity", "Risk"), strict=True):
        expect(clue).to_contain_text(name)
        expect(clue.locator(".tells")).to_be_visible()


def test_clues_without_a_number(open_game: Open, market: psycopg.Connection) -> None:
    market.execute("UPDATE market.level_clues SET low = 900, high = 900, activity = NULL")
    page = open_game()
    start(page)
    open_stock(page)
    expect(page.locator(".clues li").nth(0)).to_contain_text("Flat")
    expect(page.locator(".clues li").nth(1)).to_contain_text("N/A")
    expect(page.locator(".bar")).to_have_count(0)


@pytest.mark.parametrize(
    ("low", "high", "word", "text"),
    [
        (-1, 1_000, "Near the low", "in the lower third"),
        (-1_000, 1, "Near the high", "in the upper third"),
        (-500, 500, "In the middle", "in the middle third"),
    ],
)
def test_the_price_clue_says_where_the_price_is(
    open_game: Open, market: psycopg.Connection, low: int, high: int, word: str, text: str
) -> None:
    price = cents(1, 0, 1)
    market.execute("UPDATE market.level_clues SET low = %s, high = %s", [price + low, price + high])
    page = open_game()
    start(page)
    open_stock(page)
    clue = page.locator(".clues li").first
    expect(clue).to_contain_text(word)
    expect(clue).to_contain_text(text)


def test_every_button_shows_its_time(open_game: Open) -> None:
    page = open_game()
    start(page)
    open_stock(page)
    prices = [cents(1, 0, day) for day in range(1 - HISTORY[1], 2)]
    times = page.locator(".times button")
    assert [text.split("\n")[0] for text in times.all_inner_texts()] == [
        "1W",
        "1M",
        "3M",
        "1Y",
        "MAX",
    ]
    expect(page.locator(".times [aria-pressed=true]")).to_contain_text("MAX")
    expect(page.locator(".moved")).to_contain_text(f"since {date_of(1 - HISTORY[1]):%B %Y}")
    times.first.click()
    expect(page.locator(".times [aria-pressed=true]")).to_contain_text("1W")
    week = (prices[-1] - prices[-6]) / prices[-6] * 100
    expect(page.locator(".moved")).to_contain_text(f"({abs(week):.1f}%) in 1 week")
    expect(page.locator(".moved")).to_contain_text("Up" if week > 0 else "Down")


def test_touching_the_chart_shows_that_day_and_then_today_again(open_game: Open) -> None:
    page = open_game()
    start(page)
    open_stock(page)
    page.locator(".times button", has_text="1W").click()
    first, today = cents(1, 0, -4), cents(1, 0, 1)
    box = page.locator(".chart").bounding_box()
    assert box
    page.mouse.move(box["x"] + 2, box["y"] + 90)
    expect(page.locator(".now")).to_have_text(f"${first / 100:.2f}")
    expect(page.locator(".moved")).to_contain_text("until Jan 8, 2020")
    page.mouse.move(box["x"] + 100, box["y"] - 60)
    expect(page.locator(".now")).to_have_text(f"${today / 100:.2f}")


def test_a_finger_on_the_chart_reads_the_days(browser: Browser, address: str) -> None:
    phone = browser.new_context(
        viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
    )
    page = phone.new_page()
    page.goto(address)
    start(page)
    open_stock(page)
    page.locator(".times button", has_text="1W").tap()
    box = page.locator(".chart").bounding_box()
    assert box
    finger = phone.new_cdp_session(page)

    def touch(kind: str, x: float | None = None) -> None:
        points = [] if x is None else [{"x": box["x"] + x, "y": box["y"] + 90}]
        finger.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    touch("touchStart", 150)
    for x in range(140, 0, -10):
        touch("touchMove", x)
    expect(page.locator(".moved")).to_contain_text("until Jan 8, 2020")
    # A real finger stops to read. Right after a fast swipe, Chrome ignores a tap.
    for _ in range(4):
        page.wait_for_timeout(60)
        touch("touchMove", 10)
    touch("touchEnd")
    expect(page.locator(".moved")).to_contain_text("in 1 week")
    page.get_by_role("button", name="Trade").tap()
    expect(page.get_by_label("How many shares")).not_to_be_focused()
    phone.close()


def test_the_game_goes_on_without_the_chart(open_game: Open, games: Games) -> None:
    page = open_game()
    start(page)
    page.route("**/api/history*", lambda route: route.abort())
    page.locator(".row").first.click()
    expect(page.get_by_text("The chart did not load.")).to_be_visible()
    page.unroute("**/api/history*")
    click(page, "Try again")
    expect(page.locator(".times button").first).to_be_visible()
    page.keyboard.press("Escape")
    page.route("**/api/history*", lambda route: route.abort())
    order(page, NAMES[1], "Buy", 3)
    click(page, "Next day")
    on_day(page, 2)
    assert me(games).portfolio.shares("B") == 3


def test_the_keyboard_is_enough(open_game: Open) -> None:
    page = open_game()
    start(page)
    page.locator(".row").first.focus()
    page.keyboard.press("Enter")
    page.locator(".chart").focus()
    page.keyboard.press("Home")
    first = date_of(1 - HISTORY[1])
    expect(page.locator(".only-spoken")).to_contain_text(f"{first:%B} {first.day}, {first.year}: $")
    page.keyboard.press("ArrowRight")
    after = date_of(2 - HISTORY[1])
    expect(page.locator(".only-spoken")).to_contain_text(f"{after:%B} {after.day}, {after.year}: $")
    page.keyboard.press("End")
    expect(page.locator(".only-spoken")).to_contain_text("January 15, 2020: $")
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).to_be_hidden()


@pytest.mark.parametrize("font", ["ui-rounded, system-ui", "Verdana, DejaVu Sans"])
@pytest.mark.parametrize("size", [SMALL_PHONE, IPHONE, COMPUTER])
def test_the_order_says_how_many_shares_you_own(
    open_game: Open, games: Games, size: tuple[int, int], font: str
) -> None:
    games.start("me", 1)
    games.play("me", 1, 1, [Order("A", "buy", 57), Order("B", "buy", 1)])
    page = open_game(size)
    page.evaluate("font => { document.body.style.fontFamily = font }", font)
    for number, text in enumerate(("You own 57 shares", "You own 1 share", "You own 0 shares")):
        open_stock(page, number)
        click(page, "Trade")
        line = page.locator("#you-own")
        for side in ("Sell", "Buy"):
            page.get_by_role("button", name=side, exact=True).click()
            expect(line).to_have_text(text)
            expect(line).to_be_in_viewport(ratio=1)
            expect(page.get_by_label("How many shares")).to_have_accessible_description(text)
            expect(page.get_by_role("button", name=f"OK, {side.lower()}")).to_be_in_viewport(
                ratio=1
            )
        assert page.evaluate("document.querySelector('dialog').scrollWidth <= innerWidth")
        page.keyboard.press("Escape")


@pytest.mark.parametrize("text", ["", "0", "-5", "1.5", "abc", "1e3", "999999999"])
def test_a_wrong_number_of_shares_is_never_taken(open_game: Open, text: str) -> None:
    page = open_game()
    start(page)
    open_stock(page)
    click(page, "Trade")
    page.get_by_label("How many shares").fill(text)
    expect(page.get_by_role("button", name="OK, buy")).to_be_disabled()


@pytest.mark.parametrize("font", ["ui-rounded, system-ui", "Verdana, DejaVu Sans"])
@pytest.mark.parametrize("size", [SMALL_PHONE, IPHONE_LARGE, IPHONE, COMPUTER])
def test_trade_is_always_in_sight(open_game: Open, size: tuple[int, int], font: str) -> None:
    page = open_game(size)
    page.evaluate("font => { document.body.style.fontFamily = font }", font)
    start(page)
    open_stock(page, 1)
    assert page.evaluate("document.querySelector('dialog').scrollWidth <= innerWidth")
    expect(page.locator("#stock-name")).to_be_focused()
    for name in ("Trade", "OK, buy"):
        button = page.get_by_role("button", name=name)
        box = button.bounding_box()
        assert box
        assert box["y"] + box["height"] <= size[1], name
        if name == "Trade":
            button.click()
    before = page.evaluate("scrollY")
    page.mouse.move(size[0] / 2, 300)
    page.mouse.wheel(0, 400)
    page.wait_for_timeout(200)
    assert page.evaluate("scrollY") == before, "The page behind the open stock must stand still"


def test_the_chart_names_its_maker(open_game: Open) -> None:
    page = open_game()
    start(page)
    open_stock(page)
    link = page.get_by_role("link", name="TradingView")
    expect(link).to_have_attribute("href", "https://www.tradingview.com/")


@pytest.mark.parametrize("size", [SMALL_PHONE, IPHONE, COMPUTER])
def test_the_day_and_the_money_are_above_the_stock(open_game: Open, size: tuple[int, int]) -> None:
    """The labels of the Joker's chart had the same style name and moved this line down."""
    page = open_game(size)
    start(page)
    open_stock(page)
    line = page.locator("dialog > p").bounding_box()
    stock = page.locator("dialog > section").bounding_box()
    assert line
    assert stock
    assert line["y"] + line["height"] <= stock["y"]
    chart = page.locator("dialog section > div").first
    expect(chart).to_have_css("background-color", "rgba(0, 0, 0, 0)")
