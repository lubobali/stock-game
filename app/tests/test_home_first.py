"""The link opens the home page, also with an open level, and every screen shows the way back."""

import pytest
from axe_playwright_python.sync_playwright import Axe
from clicks import COMPUTER, IPHONE, SMALL_PHONE, Open, click, on_day, start
from playwright.sync_api import Locator, Page, Route, expect

from stock_app.game import Games

INSIDE = """one => { const place = one.getBoundingClientRect();
    return place.left >= 0 && place.top >= 0 && place.right <= innerWidth && place.width > 0; }"""
# The sign must not lie on the title or on the logo.
FREE = """one => [...document.querySelectorAll("#sign h1, #sign p, #sign > img")].every((other) => {
    const [a, b] = [one, other].map((part) => part.getBoundingClientRect());
    return a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top; })"""


def sign(page: Page) -> Locator:
    return page.locator("#home .home-sign")


@pytest.mark.parametrize("size", [SMALL_PHONE, IPHONE, COMPUTER])
def test_with_an_open_level_the_home_page_comes_first(
    open_game: Open, games: Games, size: tuple[int, int]
) -> None:
    page = open_game(size)
    start(page)
    click(page, "Next day")
    on_day(page, 2)
    for again in (page, open_game(size, at_home=True)):
        if again is page:
            page.reload()
        expect(again.get_by_role("heading", name="Can you beat four AI bots")).to_be_visible()
        expect(again.get_by_role("button", name="Behind the game")).to_be_visible()
        expect(again.locator("#alerts")).to_be_empty()
        expect(sign(again)).to_be_hidden()
        click(again, "Continue level 1")
        on_day(again, 2)
        expect(sign(again)).to_be_visible()


@pytest.mark.parametrize("size", [SMALL_PHONE, IPHONE, COMPUTER])
def test_every_other_screen_shows_the_way_home(open_game: Open, size: tuple[int, int]) -> None:
    page = open_game(size)
    start(page)
    for screen in ("the level", "My scores", "Behind the game"):
        if screen == "My scores":
            click(page, "My scores")
            expect(page.locator("body.at-scores")).to_be_visible()
        if screen == "Behind the game":
            click(page, "Home screen")
            click(page, "Behind the game")
            expect(page.locator("body.at-behind")).to_be_visible()
        expect(sign(page)).to_have_text("Home")
        assert sign(page).evaluate(INSIDE), screen
        assert sign(page).evaluate(FREE), screen
        assert Axe().run(page).violations_count == 0, screen
        sign(page).click()
        expect(sign(page)).to_be_hidden()
        click(page, "Continue level 1")
        on_day(page, 1)


def test_the_warning_waits_for_the_level(open_game: Open) -> None:
    page = open_game(IPHONE)
    start(page)

    def last_life(route: Route) -> None:
        route.fulfill(json=route.fetch().json() | {"hearts": 1})

    page.route("**/api/state", last_life)
    page.reload()
    expect(page.get_by_role("button", name="Continue level 1")).to_be_visible()
    expect(page.locator("#alerts")).to_be_empty()
    click(page, "Continue level 1")
    expect(page.locator("#alerts")).to_contain_text("This is your last life!")
