"""No stocks, no next day: what the player sees."""

import pytest
from axe_playwright_python.sync_playwright import Axe
from clicks import COMPUTER, IPHONE, SMALL_PHONE, Open, click, me, on_day, order, start
from made_up_market import NAMES
from playwright.sync_api import expect

from stock_app.game import Games


@pytest.mark.parametrize("button", ["Next day", "Skip 5 days"])
def test_the_joker_stops_a_player_without_stocks(
    open_game: Open, games: Games, button: str
) -> None:
    page = open_game(IPHONE)
    start(page)
    click(page, button)
    expect(page.locator(".pop")).to_contain_text("No stocks, no game!")
    expect(page.locator(".pop")).to_contain_text("at least $5,000")
    on_day(page, 1)
    assert me(games).day == 1
    page.locator(".pop").click()
    expect(page.locator("#alerts")).to_be_empty()


def test_it_counts_up_to_5000_dollars(open_game: Open, games: Games) -> None:
    page = open_game(IPHONE)
    start(page)
    order(page, NAMES[0], "Buy", 100)
    expect(page.locator("#draft")).to_have_text(
        "Stocks for $3,242.00 of $5,000. Buy more to start."
    )
    click(page, "Next day")
    expect(page.locator(".pop")).to_contain_text("No stocks, no game!")
    page.locator(".pop").click()
    order(page, NAMES[1], "Buy", 40)
    expect(page.locator("#draft")).to_contain_text("2 orders wait")
    click(page, "Next day")
    on_day(page, 2)
    assert me(games).day == 2


def test_selling_everything_does_not_go_on(open_game: Open, games: Games) -> None:
    page = open_game(IPHONE)
    start(page)
    order(page, NAMES[0], "Buy", "Max")
    click(page, "Next day")
    on_day(page, 2)
    order(page, NAMES[0], "Sell", "Max")
    click(page, "Next day")
    expect(page.locator(".pop")).to_contain_text("at least one share")
    page.locator(".pop").click()
    expect(page.locator("#draft")).to_contain_text("1 order waits")  # Nothing is lost.
    order(page, NAMES[1], "Buy", 1)
    click(page, "Next day")
    on_day(page, 3)


def test_how_it_works_says_the_rule(open_game: Open) -> None:
    page = open_game()
    page.get_by_text("How it works").click()
    expect(page.get_by_text("on day 1 you buy stocks for at least $5,000")).to_be_visible()
    expect(page.get_by_text("The bots could wait with cash.")).to_be_visible()
    expect(page.get_by_text("at least $100 profit")).to_be_visible()


@pytest.mark.parametrize("font", ["ui-rounded, system-ui", "Verdana, DejaVu Sans"])
@pytest.mark.parametrize("size", [SMALL_PHONE, IPHONE, COMPUTER])
def test_the_words_fit(open_game: Open, size: tuple[int, int], font: str) -> None:
    page = open_game(size)
    page.evaluate("font => { document.body.style.fontFamily = font }", font)
    start(page)
    order(page, NAMES[0], "Buy", 100)
    click(page, "Next day")
    page.wait_for_timeout(600)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    pop, bar = page.locator(".pop").bounding_box(), page.locator("#buttons").bounding_box()
    assert pop
    assert bar
    assert pop["y"] >= 0
    assert pop["y"] + pop["height"] <= bar["y"]
    found = Axe().run(page)
    assert found.violations_count == 0, found.generate_report()
