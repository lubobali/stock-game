"""Numbers on the screen that would tell the wrong story."""

import psycopg
import pytest
from clicks import COMPUTER, SMALL_PHONE, Open, start
from playwright.sync_api import Page, expect
from stock_engine.play import Order
from test_danger_line import ALL_IN, price

from stock_app.game import Games
from stock_app.market import AIS, START_CASH
from stock_app.results import show_result
from stock_app.rules import DANGER_LINE
from stock_app.saves import ended_levels

LINE = DANGER_LINE - 1
# The money is inside its box.
INSIDE = """() => document.documentElement.scrollWidth <= innerWidth
    && [...document.querySelectorAll(".race li")].every((box) => {
        const range = document.createRange();
        range.selectNodeContents(box.querySelector("span"));
        const [inner, outer] = [range.getBoundingClientRect(), box.getBoundingClientRect()];
        return inner.left >= outer.left && inner.right <= outer.right;
    })"""


@pytest.fixture
def stopped(games: Games, market: psycopg.Connection) -> Games:
    """The level is over on day 4. One bot has a profit on this day."""
    price(market, 1, START_CASH)
    price(market, 4, LINE)
    market.execute("UPDATE market.ai_days SET total = 1050000 WHERE player = 'Claude'")
    games.start("me", 1)
    games.play("me", 1, 1, ALL_IN)
    now = games.position("me")
    while now and not now.finished:
        now = games.skip("me", 1, now.day)
    assert now
    assert (now.day, now.total) == (4, LINE)
    return games


def test_a_level_that_stopped_is_not_compared_with_30_days(
    stopped: Games, market: psycopg.Connection
) -> None:
    """The best result is for all 30 days. Nobody knows the best one for 4 days."""
    now = stopped.position("me")
    assert now
    result = show_result(market, now, ended_levels(market, "me", 1, 1))
    assert (result.stopped, result.best) == (True, None)
    assert {one.possible for one in result.race} == {None}


def test_the_page_of_a_level_that_stopped(stopped: Games, open_game: Open) -> None:
    page = open_game(SMALL_PHONE)
    page.get_by_role("button", name="My scores").click()
    page.locator(".level").first.click()
    page.get_by_text("More about this level").click()
    expect(page.locator(".runner")).to_have_count(5)
    expect(page.locator(".best")).to_have_count(0)
    expect(page.locator(".runner .part")).to_have_count(0)
    bot = page.locator(".runner", has_text="Claude")
    expect(bot).to_contain_text("$10,500.00")
    expect(bot).not_to_contain_text("profit")
    expect(page.locator(".runner.you")).to_contain_text("lost money")


def totals(market: psycopg.Connection, *cents: int) -> None:
    for name, total in zip(AIS, cents, strict=True):
        market.execute("UPDATE market.ai_days SET total = %s WHERE player = %s", [total, name])


def tiles(page: Page) -> dict[str, str]:
    race = page.get_by_role("list", name="The places")
    expect(race.locator("li")).to_have_count(5)
    return {
        tile.locator("b").inner_text(): tile.locator("span").inner_text()
        for tile in race.locator("li").all()
    }


@pytest.mark.parametrize("font", ["ui-rounded, system-ui", "Verdana, DejaVu Sans"])
@pytest.mark.parametrize("size", [SMALL_PHONE, COMPUTER])
def test_one_cent_ahead_can_be_seen(
    open_game: Open, market: psycopg.Connection, size: tuple[int, int], font: str
) -> None:
    totals(market, START_CASH + 1, START_CASH, 1_020_000, 1_234_567)
    page = open_game(size)
    page.evaluate("font => { document.body.style.fontFamily = font }", font)
    start(page)
    assert tiles(page) == {
        "DeepSeek": "$12,346",
        "Grok": "$10,200",
        "ChatGPT": "$10,000.01",
        "You": "$10,000.00",
        "Claude": "$10,000.00",
    }
    assert page.evaluate(INSIDE)


def test_the_same_money_stays_short(open_game: Open, market: psycopg.Connection) -> None:
    totals(market, *[START_CASH] * 4)
    page = open_game()
    start(page)
    assert set(tiles(page).values()) == {"$10,000"}


def test_the_result_shows_the_cents_too(
    open_game: Open, games: Games, market: psycopg.Connection
) -> None:
    games.start("me", 1)
    games.play("me", 1, 1, [Order("A", "buy", 1)])
    games.play("me", 1, 2, [Order("A", "sell", 1)])
    now = games.position("me")
    while now and not now.finished:
        now = games.skip("me", 1, now.day)
    assert now
    total = now.total
    market.execute("UPDATE market.ai_results SET total = %s WHERE player = 'Claude'", [total + 1])
    page = open_game()
    page.get_by_role("button", name="My scores").click()
    page.locator(".level").first.click()
    shown = tiles(page)
    assert (shown["You"], shown["Claude"]) == (
        f"${total / 100:,.2f}",
        f"${(total + 1) / 100:,.2f}",
    )
