"""How many different stocks can come in a new game: only sets with bots count."""

from itertools import pairwise

import psycopg
from clicks import IPHONE, SMALL_PHONE, Open
from playwright.sync_api import Route, expect

from stock_app.game import Games
from stock_app.market import open_levels


def test_a_stock_in_two_sets_counts_once(games: Games, market: psycopg.Connection) -> None:
    [(sets,)] = market.execute("SELECT count(DISTINCT level) FROM market.ai_results").fetchall()
    assert open_levels(market).stocks == 5 * sets
    # Set 2 gets a stock of set 1.
    market.execute(
        "UPDATE market.levels SET stock = 'MADE1A' WHERE (level, slot) = (2, 'A')"
        " AND version = (SELECT version FROM market.live)"
    )
    assert open_levels(market).stocks == 5 * sets - 1


def test_a_set_without_bots_does_not_count(games: Games, market: psycopg.Connection) -> None:
    before = open_levels(market)
    market.execute("DELETE FROM market.ai_results WHERE level = %s", [before.levels])
    after = open_levels(market)
    assert (after.levels, after.stocks) == (before.levels - 1, before.stocks - 5)


def test_only_real_answers_of_the_bots_count(games: Games, market: psycopg.Connection) -> None:
    """29 for each bot and set: on day 30 nobody trades. The program without an AI is no bot."""
    ready = open_levels(market)
    assert ready.answers == 4 * 29 * ready.levels
    assert ready.bot_games == 4 * ready.levels
    market.execute("DELETE FROM market.ai_days WHERE (level, day, player) = (1, 7, 'Grok')")
    assert open_levels(market).answers == ready.answers - 1


def test_the_first_page_says_that_the_bots_really_played(
    open_game: Open, market: psycopg.Connection
) -> None:
    page = open_game(IPHONE)
    ready = open_levels(market)
    box = page.get_by_role("region", name="The bots already played")
    for text in (
        f"{ready.bot_games} full 30-day games",
        f"{ready.answers:,} real AI answers",
        "0 made-up scores",
    ):
        expect(box).to_contain_text(text)
    expect(page.get_by_role("button", name="Play level 1")).to_be_in_viewport(ratio=1)


def test_the_first_page_says_the_number(open_game: Open, market: psycopg.Connection) -> None:
    number = open_levels(market).stocks
    page = open_game(IPHONE)
    expect(page.locator(".promise")).to_contain_text(f"{number} real US stocks")


def test_on_the_smallest_phone_nothing_overlaps(open_game: Open) -> None:
    page = open_game(SMALL_PHONE)
    chips = [chip.bounding_box() for chip in page.locator(".chips .chip").all()]
    for left, right in pairwise(chips):
        assert left["x"] + left["width"] <= right["x"]
    flag, sign = (page.locator(x).bounding_box() for x in (".subtitle img", ".sign"))
    assert flag["x"] >= sign["x"] + 10
    for number in page.locator(".really li b").all():
        assert number.evaluate("one => one.scrollWidth <= one.clientWidth")


def test_the_scoreboard_has_place_for_30_sets(open_game: Open) -> None:
    page = open_game(SMALL_PHONE)

    def bigger(route: Route) -> None:
        state = route.fetch().json()
        route.fulfill(json=state | {"answers": 3_480, "bot_games": 120, "stocks": 75})

    page.route("**/api/state", bigger)
    page.reload()
    numbers = page.locator(".really li b")
    expect(numbers).to_have_text(["120", "3,480", "0"])
    for number in numbers.all():
        assert number.evaluate("one => one.scrollWidth <= one.clientWidth")
