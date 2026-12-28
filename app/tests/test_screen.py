"""The game in a real browser, on a phone and on a computer."""

import psycopg
import pytest
from axe_playwright_python.sync_playwright import Axe
from clicks import (
    COMPUTER,
    IPHONE,
    IPHONE_LARGE,
    PHONE,
    SMALL_PHONE,
    Open,
    click,
    me,
    on_day,
    open_stock,
    order,
    reload,
    start,
)
from made_up_market import NAMES, made_up_round
from playwright.sync_api import expect
from stock_engine.play import Order, play_round

from stock_app.game import Games

WIDER = "document.documentElement.scrollWidth - document.documentElement.clientWidth"


@pytest.mark.parametrize("size", [PHONE, COMPUTER])
def test_a_complete_level(open_game: Open, games: Games, size: tuple[int, int]) -> None:
    page = open_game(size)
    start(page)
    order(page, NAMES[0], "Buy", 40)
    order(page, NAMES[2], "Buy", 71)
    click(page, "Next day")
    on_day(page, 2)
    order(page, NAMES[0], "Sell", 15)
    click(page, "Next day")
    on_day(page, 3)
    click(page, "Next day")  # Tomorrow the Joker asks, so there is nothing to skip.
    for day, days in ((4, 5), (9, 2), (11, 5), (16, 5), (21, 5)):
        on_day(page, day)
        assert page.evaluate(WIDER) <= 0
        expect(page.locator("#total")).to_have_text(f"${me(games).total / 100:,.2f}")
        click(page, f"Skip {days} days")
    on_day(page, 26)
    click(page, "Skip 4 days")
    expect(page.get_by_text("Level 1 passed!")).to_be_visible()
    expect(page.get_by_role("button", name="Play level 2")).to_be_visible()
    moves = [[Order("A", "buy", 40), Order("C", "buy", 71)], [Order("A", "sell", 15)]]
    assert me(games).days == play_round(made_up_round(1), [*moves, *[[]] * 27])


# Letters are wider on some phones and on Linux
FONTS = pytest.mark.parametrize("font", ["ui-rounded, system-ui", "Verdana, DejaVu Sans"])
USE_FONT = "font => { document.body.style.fontFamily = font }"


def test_orders_wait_until_next_day(open_game: Open, games: Games) -> None:
    page = open_game()
    start(page)
    order(page, NAMES[0], "Buy", 10)
    expect(page.locator("#draft")).to_have_text('1 order waits for "Next day". Not saved yet.')
    expect(page.locator(".row", has_text=NAMES[0])).to_contain_text("Buy 10 today")
    expect(page.get_by_role("button", name="Skip 3 days")).to_be_disabled()
    assert me(games).day == 1
    page.locator(".row", has_text=NAMES[0]).click()
    expect(page.get_by_label("How many shares")).to_have_value("10")
    click(page, "Take this order back")
    expect(page.locator("#draft")).to_have_count(0)
    expect(page.get_by_role("button", name="Skip 3 days")).to_be_enabled()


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


def test_the_exact_date_moves_every_day(open_game: Open) -> None:
    page = open_game()
    start(page)
    expect(page.locator("#date")).to_have_text("January 15, 2020")
    open_stock(page)
    expect(page.locator(".when")).to_contain_text("Today: January 15, 2020")
    page.keyboard.press("Escape")
    click(page, "Next day")
    expect(page.locator("#date")).to_have_text("January 16, 2020")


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
    open_stock(page)
    check()
    click(page, "Trade")
    check()


@FONTS
def test_long_names_and_five_orders_fit_on_a_small_phone(
    open_game: Open, market: psycopg.Connection, font: str
) -> None:
    name = "International <b>Consolidated</b> Holdings & Manufacturing Corporation"
    market.execute("UPDATE market.levels SET name = %s || ' ' || slot", [name])
    page = open_game(SMALL_PHONE)
    page.evaluate(USE_FONT, font)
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
    reload(new)
    click(new, "Skip 3 days")
    on_day(new, 4)
    click(old, "Next day")
    on_day(old, 4)
    expect(old.locator("#message")).to_contain_text("maybe in another tab")
    assert me(games).day == 4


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
    fits = """() => {
      const line = document.querySelector(".bulbs rect");
      const gap = parseFloat(getComputedStyle(line).strokeDasharray.split(",")[1]);
      const bulbs = line.getTotalLength() / gap;
      return gap > 15 && Math.abs(bulbs - Math.round(bulbs)) < 0.02;
    }"""
    # Not wait_for_function: the page forbids code from outside, so it fails if it must look twice.
    for _ in range(30):
        if page.evaluate(fits):
            break
        page.wait_for_timeout(100)
    assert page.evaluate(fits)


@FONTS
@pytest.mark.parametrize(
    ("size", "at_least"), [(IPHONE_LARGE, 1.0), (COMPUTER, 1.0), (IPHONE, 0.4)]
)
def test_nobody_overlooks_the_fifth_stock(
    open_game: Open, size: tuple[int, int], at_least: float, font: str
) -> None:
    page = open_game(size)
    page.evaluate(USE_FONT, font)
    start(page)
    row, bar = page.locator(".row").nth(4).bounding_box(), page.locator("#buttons").bounding_box()
    assert row
    assert bar
    assert (bar["y"] - row["y"]) / row["height"] >= at_least


def test_a_row_says_what_it_costs_and_what_to_do(open_game: Open, games: Games) -> None:
    page = open_game()
    start(page)
    row = page.locator(".row").first
    before, today, after = (made_up_round(1).prices_on(day)["A"] for day in (1, 2, 3))
    expect(row.locator(".to-trade")).to_have_text("Buy")
    order(page, NAMES[0], "Buy", 10)
    click(page, "Next day")
    on_day(page, 2)
    expect(row.locator(".to-trade")).to_have_text("Trade")
    for old, new in ((before, today), (today, after)):
        moved = new - old
        assert moved != 0
        sign = "▲ +" if moved > 0 else "▼ −"  # noqa: RUF001
        expect(row.locator(".price")).to_have_text(
            f"${new / 100:,.2f}{sign}${abs(moved) / 100:,.2f}"
        )
        click(page, "Next day")
    expect(page.locator(".row .to-trade", has_text="Buy")).to_have_count(4)


def test_the_stocks_you_own_stand_out(open_game: Open) -> None:
    page = open_game()
    start(page)
    expect(page.locator(".row.own")).to_have_count(0)
    order(page, "Harbor Coffee", "Buy", 50)
    click(page, "Next day")
    on_day(page, 2)
    expect(page.locator(".row.own")).to_have_count(1)
    expect(page.locator(".row.own")).to_contain_text("Harbor Coffee")
    expect(page.locator(".row.own")).to_contain_text("You own 50")
    order(page, "Harbor Coffee", "Sell", 10)
    expect(page.locator(".row.own")).to_contain_text("Sell 10 today")


def test_the_buttons_are_near_the_stocks_on_a_big_screen(open_game: Open) -> None:
    page = open_game((1400, 1200))
    start(page)
    row, bar = page.locator(".row").nth(4).bounding_box(), page.locator("#buttons").bounding_box()
    assert row
    assert bar
    assert 0 <= bar["y"] - (row["y"] + row["height"]) < 40


def test_it_says_that_the_five_stocks_stay_for_the_whole_level(open_game: Open) -> None:
    page = open_game()
    expect(page.get_by_text("5 levels, 3 lives.")).to_be_visible()
    expect(page.get_by_text("Every level: 5 real stocks for 30 days.")).to_be_visible()
    start(page)
    expect(page.get_by_text("Level 1: same 5 stocks all 30 days")).to_be_visible()


def test_it_says_how_it_works(open_game: Open) -> None:
    page = open_game()
    page.get_by_text("How it works").click()
    for text in ("never a later one", "no names and no dates", "come back in another level"):
        expect(page.get_by_text(text)).to_be_visible()
