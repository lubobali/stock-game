"""The result of a level and My scores, in a real browser."""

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
    me,
    on_day,
    order,
    start,
    to_the_end,
)
from made_up_market import NAMES
from playwright.sync_api import Page, expect
from stock_engine.play import Order

from stock_app.game import Games

WIDER = "document.documentElement.scrollWidth - document.documentElement.clientWidth"


def play_level(games: Games, level: int, *orders: Order) -> None:
    """Without the browser. The orders are for day 1."""
    games.start("me", level)
    games.play("me", level, 1, list(orders))
    to_the_end(games, "me", level)


def go_home(page: Page) -> None:
    page.get_by_role("button", name="Home screen").click()


@pytest.mark.parametrize("size", [PHONE, COMPUTER])
def test_the_result_opens_by_itself(open_game: Open, games: Games, size: tuple[int, int]) -> None:
    page = open_game(size)
    start(page)
    order(page, NAMES[0], "Buy", 40)
    click(page, "Next day")
    for day, days in ((2, 2), (4, 5), (9, 2), (11, 5), (16, 5), (21, 5), (26, 4)):
        on_day(page, day)
        click(page, f"Skip {days} days")
    expect(page.get_by_text("Level 1 passed!")).to_be_visible()
    assert page.evaluate("scrollY") == 0
    expect(page.locator(".race .you")).to_be_visible()
    for text in ("Cash $", "In stocks $", "Level 1, day 30 of 30"):
        expect(page.locator("#screen .money")).to_contain_text(text)
    joker = page.get_by_role("region", name="Not bad...")
    expect(joker).to_contain_text("In level 2 you must beat 2 bots. New stocks, new questions!")
    expect(page.locator(".best")).to_be_hidden()
    page.get_by_text("More about this level").click()
    expect(page.locator(".runner")).to_have_count(5)
    expect(page.locator(".runner.you")).to_contain_text(f"${me(games).total / 100:,.2f}")
    expect(page.locator(".best")).to_contain_text("$20,000.00")
    expect(page.get_by_text("One level is mostly luck.")).to_be_visible()
    real = page.locator(".real-scores")
    expect(real).to_have_count(1)
    expect(real).to_contain_text("Real bot scores.")
    expect(real).to_contain_text("The AI bots played these 30 days before you.")
    expect(page.get_by_text("January 15, 2020 to February 25, 2020")).to_be_visible()
    first = page.locator(".traded li").first
    expect(first).to_contain_text(NAMES[0])
    expect(first).to_contain_text("1 trade: bought 40, sold 0, kept 40 to the end")
    expect(page.locator(".traded li")).to_have_count(5)
    click(page, "Play level 2")
    expect(page.locator("#screen .money")).to_contain_text("Level 2, day 1 of 30")


def test_my_scores_opens_from_every_page(open_game: Open, games: Games) -> None:
    play_level(games, 1, Order("A", "buy", 40))
    page = open_game()
    title = page.get_by_role("heading", name="My scores")
    page.get_by_role("button", name="My scores").click()  # 1. The home screen
    expect(title).to_be_visible()
    page.locator(".level").first.click()
    expect(page.locator(".verdict")).to_be_visible()
    page.get_by_text("More about this level").click()
    page.get_by_role("button", name="My scores").click()  # 2. The result
    expect(title).to_be_visible()
    click(page, "Play level 2")
    on_day(page, 1)
    page.get_by_role("button", name="My scores").click()  # 3. During a level
    expect(title).to_be_visible()
    expect(page.locator(".now-open")).to_contain_text("Day 1 of 30")
    page.locator(".now-open").click()
    on_day(page, 1)


def test_my_scores_shows_the_open_level(open_game: Open, games: Games) -> None:
    games.start("me", 1)
    games.play("me", 1, 1, [Order("A", "buy", 40)])
    games.skip("me", 1, 2)
    page = open_game()
    page.get_by_role("button", name="My scores").click()
    profit = me(games).total - 1_000_000
    assert profit != 0
    assert money(page.locator("#all").inner_text()) == profit
    expect(page.get_by_text("Total so far · Level 1, day 4 of 30")).to_be_visible()
    expect(page.get_by_text("Last day")).to_be_visible()
    prices = me(games).round.prices_on
    last = 40 * (prices(4)["A"] - prices(3)["A"])
    assert last != 0
    assert money(page.locator("#last-day").inner_text()) == last
    expect(page.get_by_text("of 5 against the AI bots")).to_be_visible()
    expect(page.locator(".level")).to_have_count(0)  # The same number is not there twice.


def test_my_scores_adds_the_open_level(open_game: Open, games: Games) -> None:
    play_level(games, 1, Order("A", "buy", 40))
    first = me(games).total - 1_000_000
    games.start("me", 2)
    games.play("me", 2, 1, [Order("B", "buy", 25)])
    page = open_game()
    page.get_by_role("button", name="My scores").click()
    expect(page.get_by_text("Total so far · all tries, with level 2 now")).to_be_visible()
    expect(page.get_by_text("1 try finished")).to_be_visible()
    second = me(games).total - 1_000_000
    assert money(page.locator("#all").inner_text()) == first + second
    row = page.locator(".now-open")
    expect(row).to_contain_text("Day 2 of 30")
    assert money(row.locator(".up, .down").inner_text()) == second


def test_home_and_back_loses_nothing(open_game: Open, games: Games) -> None:
    page = open_game()
    start(page)
    order(page, NAMES[0], "Buy", 10)
    go_home(page)
    expect(page.get_by_role("button", name="Continue level 1")).to_be_visible()
    click(page, "Continue level 1")
    expect(page.locator("#draft")).to_contain_text("1 order waits")
    page.get_by_role("button", name="My scores").click()
    expect(page.get_by_text("Total so far · Level 1, day 1 of 30")).to_be_visible()
    expect(page.get_by_text("Last day")).to_have_count(0)  # Nothing has changed yet.
    page.get_by_role("button", name="Continue level 1").click()
    expect(page.locator("#draft")).to_contain_text("1 order waits")
    click(page, "Next day")
    on_day(page, 2)
    assert me(games).portfolio.shares("A") == 10


def test_the_scores_show_every_level_and_stock(open_game: Open, games: Games) -> None:
    play_level(games, 1, Order("A", "buy", 40))
    play_level(games, 2, Order("B", "buy", 25), Order("C", "buy", 5))
    page = open_game()
    page.get_by_role("button", name="My scores").click()
    expect(page.get_by_text("2 tries finished")).to_be_visible()
    expect(page.locator(".level")).to_have_count(2)
    expect(page.locator(".bots li")).to_have_count(4)
    expect(page.locator(".bots li").first).to_contain_text("of 2")
    expect(page.locator(".traded li")).to_have_count(3)
    profits = [money(text) for text in page.locator(".level .up, .level .down").all_inner_texts()]
    assert sum(profits) == money(page.locator("#all").inner_text())
    stocks = page.locator(".traded .up, .traded .down").all_inner_texts()
    assert sum(money(text) for text in stocks) == sum(profits)


def money(text: str) -> int:
    """'▼ −$1,234.50' is -123450 cents."""  # noqa: RUF002
    cents = int("".join(letter for letter in text if letter.isdigit()))
    return cents if "+" in text else -cents


def test_wins_and_ties_are_two_numbers(
    open_game: Open, games: Games, market: psycopg.Connection
) -> None:
    """Three levels without a trade: $10,000 each. One win and two ties against Grok."""
    totals = {1: 990_000, 2: 1_000_000, 3: 1_000_000}
    for level, total in totals.items():
        market.execute(
            "UPDATE market.ai_results SET total = %s WHERE level = %s AND player = 'Grok'",
            [total, level],
        )
        play_level(games, level)
    page = open_game()
    page.get_by_role("button", name="My scores").click()
    grok = page.locator(".bots li", has_text="Grok")
    expect(grok).to_contain_text("1 of 3")
    expect(grok).to_contain_text("2 tied")


def test_trades_only_in_the_open_level(open_game: Open, games: Games) -> None:
    play_level(games, 1)
    games.start("me", 2)
    games.play("me", 2, 1, [Order("A", "buy", 1)])
    page = open_game()
    page.get_by_role("button", name="My scores").click()
    expect(page.get_by_text("No trades in finished tries yet.")).to_be_visible()


@pytest.mark.parametrize(
    ("problem", "why"),
    [
        ("too long", "answer was too long and was cut off"),
        ("refused", "did not want to answer"),
        ("wrong form", "answer had the wrong form"),
        ("against the rules", "orders were against the rules"),
    ],
)
def test_the_result_says_why_a_bot_waited(
    open_game: Open, games: Games, market: psycopg.Connection, problem: str, why: str
) -> None:
    market.execute(
        "UPDATE market.ai_days SET status = 'broken', problem = %s"
        " WHERE player = 'DeepSeek' AND level = 1 AND day IN (2, 3)",
        [problem],
    )
    play_level(games, 1)
    page = open_game()
    page.get_by_role("button", name="My scores").click()
    page.locator(".level").first.click()
    page.get_by_text("More about this level").click()
    line = page.locator(".waits li")
    expect(line).to_have_count(1)
    expect(line).to_contain_text("DeepSeek waited on 2 days")
    expect(line).to_contain_text(why)


def test_continue_shows_the_newest_day(open_game: Open, games: Games) -> None:
    """The player goes on in another window. This one must not go back to its old day."""
    page = open_game()
    start(page)
    page.get_by_role("button", name="My scores").click()
    games.skip("me", 1, 1)
    page.get_by_role("button", name="Continue level 1").click()
    on_day(page, 4)


def test_almost_perfect_is_not_100_percent(
    open_game: Open, games: Games, market: psycopg.Connection
) -> None:
    play_level(games, 1, Order("C", "buy", 100))
    total = me(games).total
    assert total > 1_000_000
    for best, text in ((total, "100% of the best"), (total + 1, "over 99% of the best")):
        market.execute("UPDATE market.perfect_answers SET total = %s", [best])
        page = open_game()
        page.get_by_role("button", name="My scores").click()
        page.locator(".level").first.click()
        page.get_by_text("More about this level").click()
        expect(page.locator(".runner.you")).to_contain_text(text)


def test_a_page_that_does_not_load_can_be_tried_again(open_game: Open, games: Games) -> None:
    play_level(games, 1)
    page = open_game()
    page.route("**/api/scores", lambda route: route.abort())
    page.get_by_role("button", name="My scores").click()
    expect(page.locator("#message")).to_contain_text("This page did not load")
    page.unroute("**/api/scores")
    click(page, "Try again")
    expect(page.get_by_role("heading", name="My scores")).to_be_visible()
    expect(page.locator("#message")).to_be_hidden()


@pytest.mark.parametrize("font", ["ui-rounded, system-ui", "Verdana, DejaVu Sans"])
@pytest.mark.parametrize("size", [SMALL_PHONE, IPHONE, COMPUTER])
def test_long_names_and_big_numbers_fit(
    open_game: Open,
    games: Games,
    market: psycopg.Connection,
    size: tuple[int, int],
    font: str,
) -> None:
    name = "International <b>Consolidated</b> Holdings & Manufacturing Corporation"
    market.execute("UPDATE market.levels SET name = %s || ' ' || slot", [name])
    market.execute("UPDATE market.ai_results SET total = 123456789 WHERE player = 'Grok'")
    market.execute("UPDATE market.ai_days SET status = 'broken'")
    play_level(games, 1, Order("A", "buy", 1), Order("C", "buy", 100))
    games.start("me", 2)  # An open level is a row too.
    games.play("me", 2, 1, [Order("A", "buy", 90)])
    page = open_game(size)
    page.evaluate("font => { document.body.style.fontFamily = font }", font)
    page.get_by_role("button", name="My scores").click()
    expect(page.locator(".level")).to_have_count(2)
    assert page.evaluate(WIDER) <= 0
    assert inside(page)
    page.locator(".level").first.click()
    expect(page.locator(".verdict")).to_be_visible()
    page.get_by_text("More about this level").click()
    assert page.evaluate(WIDER) <= 0
    assert inside(page)
    expect(page.get_by_text(name).first).to_be_visible()


def inside(page: Page) -> bool:
    """No text sticks out of its box."""
    return page.evaluate(
        """() => [...document.querySelectorAll(".level, .runner, .bots li, .traded, .money")]
          .every((box) => box.scrollWidth <= box.clientWidth + 1)"""
    )


def test_everybody_can_use_the_new_pages(open_game: Open, games: Games) -> None:
    play_level(games, 1, Order("A", "buy", 40))
    page = open_game()

    def check() -> None:
        found = Axe().run(page)
        assert found.violations_count == 0, found.generate_report()
        for button in page.locator("button:visible").all():
            box = button.bounding_box()
            assert box is not None
            assert min(box["width"], box["height"]) >= 44, button.inner_text()

    page.get_by_role("button", name="My scores").click()
    expect(page.locator(".level")).to_be_visible()
    check()
    page.locator(".level").press("Enter")
    expect(page.locator(".verdict")).to_be_visible()
    page.get_by_text("More about this level").click()
    check()
    expect(page.get_by_text("Not financial advice.")).to_be_visible()


@pytest.mark.parametrize("size", [PHONE, SMALL_PHONE, COMPUTER])
def test_every_text_of_a_try_is_on_one_line(
    open_game: Open, games: Games, size: tuple[int, int]
) -> None:
    play_level(games, 1, Order("A", "buy", 40))
    page = open_game(size)
    click(page, "My scores")
    parts = page.locator(".level").first.locator(":scope > *")
    expect(parts).to_have_count(5)
    for part in parts.all():
        lines = part.evaluate(
            "one => { const all = document.createRange(); all.selectNodeContents(one);"
            " return new Set([...all.getClientRects()].map((r) => Math.round(r.bottom / 6))).size }"
        )
        assert lines == 1, part.inner_text()
    assert page.evaluate(WIDER) <= 0
