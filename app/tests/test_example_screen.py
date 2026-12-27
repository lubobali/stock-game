"""The card with a similar moment from the past, in a real browser."""

import re

import psycopg
import pytest
from build_library import build
from clicks import COMPUTER, PHONE, SMALL_PHONE, Open, click, in_order, me, on_day
from playwright.sync_api import Page, Route, expect
from psycopg_pool import ConnectionPool

from stock_app.example import show_example
from stock_app.game import Games


@pytest.fixture
def site(games: Games, pool: ConnectionPool, market: psycopg.Connection) -> Games:
    build(market)
    return Games(pool, in_order, rules=2)


def solve(page: Page) -> None:
    """The first question: which one is closest to its highest price? Summit Software."""
    click(page, "Play level 1")
    page.locator(".answer", has_text="Summit Software").click()
    click(page, "Answer: Summit Software")


@pytest.mark.parametrize("size", [PHONE, SMALL_PHONE, COMPUTER])
def test_the_card(
    open_game: Open, games: Games, market: psycopg.Connection, size: tuple[int, int]
) -> None:
    page = open_game(size)
    solve(page)
    past = page.get_by_role("region", name="From the past")
    expect(past).to_contain_text("This looked similar in the past")
    example = show_example(market, me(games), 1)
    for text in (example.name, f"{example.date:%B %Y}", example.text, "in 10 days"):
        expect(past).to_contain_text(text)
    sign = "▲ +" if example.after > 0 else "▼ −"  # noqa: RUF001
    expect(past).to_contain_text(f"{sign}{abs(example.after) / 10:.1f}% in 10 days")
    expect(past).to_contain_text("This time it can go differently. You decide what to buy.")
    points = past.locator("polyline").get_attribute("points").split(" ")
    heights = [float(point.split(",")[1]) for point in points]
    assert len(heights) == 21
    # Higher prices are higher up on the page.
    assert heights.index(min(heights)) == example.prices.index(max(example.prices))
    assert (heights[20] < heights[10]) == (example.after > 0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    click(page, "Now trade")
    on_day(page, 1)
    expect(page.locator(".row")).to_have_count(5)
    expect(past).to_have_count(0)


@pytest.mark.parametrize("way", ["nothing", "error", "lost"])
def test_without_an_example_the_game_goes_on(open_game: Open, way: str) -> None:
    def answer(route: Route) -> None:
        if way == "lost":
            route.abort()
        elif way == "nothing":
            route.fulfill(json=None)
        else:
            route.fulfill(status=500, json={"detail": "broken"})

    page = open_game()
    page.route("**/api/example*", answer)
    solve(page)
    past = page.get_by_role("region", name="From the past")
    expect(past).to_contain_text("I found no moment in the past that looked like this one.")
    expect(page.locator("#message")).to_be_hidden()
    click(page, "Now trade")
    on_day(page, 1)


def test_nobody_waits_for_it(open_game: Open) -> None:
    waiting: list[Route] = []
    page = open_game()
    page.route("**/api/example*", waiting.append)
    solve(page)
    expect(page.get_by_text("I look for a similar moment in the past...")).to_be_visible()
    click(page, "Now trade")
    on_day(page, 1)
    waiting[0].continue_()
    click(page, "Next day")
    on_day(page, 2)
    expect(page.get_by_role("region", name="From the past")).to_have_count(0)


def explains(page: Page, text: str | None) -> None:
    page.route("**/api/explain", lambda route: route.fulfill(json={"text": text}))


def test_the_words_of_the_ai(open_game: Open) -> None:
    page = open_game()
    explains(page, "Old and new look similar. <b>Hello</b>")
    solve(page)
    past = page.get_by_role("region", name="From the past")
    expect(past).to_contain_text("Old and new look similar. <b>Hello</b>")  # Never as HTML
    expect(past).to_contain_text("Written by AI. Our code checked every number.")
    expect(past).not_to_contain_text("is 2.2% below")
    expect(past).to_contain_text("This time it can go differently.")


@pytest.mark.parametrize("way", ["refused", "error", "lost"])
def test_without_the_ai_our_own_words_come(open_game: Open, way: str) -> None:
    page = open_game()
    if way == "refused":
        explains(page, None)
    elif way == "error":
        page.route("**/api/explain", lambda route: route.fulfill(status=500, json={"text": "Oh"}))
    else:
        page.route("**/api/explain", lambda route: route.abort())
    solve(page)
    past = page.get_by_role("region", name="From the past")
    expect(past).to_contain_text("Summit Software is 2.2% below its highest price of a year.")
    expect(past).not_to_contain_text("Written by AI")
    expect(page.locator("#message")).to_be_hidden()


def test_nobody_waits_for_the_ai(open_game: Open) -> None:
    waiting: list[Route] = []
    page = open_game()
    page.route("**/api/explain", waiting.append)
    solve(page)
    expect(page.get_by_text("The Joker writes...")).to_be_visible()
    expect(page.locator("svg.old")).to_be_visible()
    click(page, "Now trade")
    on_day(page, 1)
    click(page, "Next day")
    on_day(page, 2)
    waiting[0].fulfill(json={"text": "Too late"})
    expect(page.get_by_text("Too late")).to_have_count(0)


def test_no_advice(open_game: Open) -> None:
    page = open_game()
    solve(page)
    expect(page.get_by_text("This looked similar in the past")).to_be_visible()
    text = page.locator("#screen").inner_text().lower()
    assert not re.search(r"\b(should|will|sell|recommend|good time)\b", text)
