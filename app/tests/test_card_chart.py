"""The chart of a question: its three dots must stand on the line, in every size of the window."""

import re

import psycopg
import pytest
from clicks import COMPUTER, SMALL_PHONE, Open, me
from playwright.sync_api import Page, expect
from test_card_screen import ask, chart_is_drawn, site  # noqa: F401

from stock_app.game import Games
from stock_app.past import Chart

DOTS = """() => [...document.querySelectorAll(".mark")].map((dot) => {
    const box = dot.closest(".form").getBoundingClientRect(), at = dot.getBoundingClientRect();
    return [(at.x + at.width / 2 - box.x) / box.width, (at.y + at.height / 2 - box.y) / box.height];
})"""


def on_the_line(page: Page, chart: Chart) -> bool:
    """The highest price is 10% below the top of the box, and the lowest one 24% above its end."""
    low, high = min(chart.prices), max(chart.prices)
    for (x, y), mark in zip(page.evaluate(DOTS), chart.marks, strict=True):
        price = chart.prices[mark]
        if abs(x - mark / (len(chart.prices) - 1)) > 0.05:
            return False
        if abs(y - (0.1 + 0.66 * (high - price) / (high - low))) > 0.05:
            return False
    return True


@pytest.mark.parametrize("sizes", [(COMPUTER, SMALL_PHONE), (SMALL_PHONE, COMPUTER)])
def test_the_dots_stay_on_the_line(
    open_game: Open,
    site: Games,  # noqa: F811
    market: psycopg.Connection,
    sizes: tuple[tuple[int, int], tuple[int, int]],
) -> None:
    ask(site, market, "price chart")
    page = open_game(sizes[0])
    chart_is_drawn(page)
    chart = me(site).question.card.chart
    for width, height in (sizes[0], sizes[1]):
        page.set_viewport_size({"width": width, "height": height})
        for _ in range(30):
            if on_the_line(page, chart):
                break
            page.wait_for_timeout(100)
        assert on_the_line(page, chart), page.evaluate(DOTS)
        last = page.locator(".chart-label").last.bounding_box()
        box = page.locator(".form").bounding_box()
        assert last["x"] + last["width"] <= box["x"] + box["width"]


def test_a_player_hears_and_sees_the_same_steps(
    open_game: Open,
    site: Games,  # noqa: F811
    market: psycopg.Connection,
) -> None:
    """The steps are up, up, down, up, up. The signs are words for a player who does not see."""
    ask(site, market, "weekly return")
    row = open_game(SMALL_PHONE).locator(".row.answer").first
    expect(row.locator(".arrows i")).to_have_text(["▲", "▲", "▼", "▲", "▲"])
    expect(row.locator(".only-spoken").first).to_have_text("up, up, down, up, up")


def test_a_percent_has_the_sign_of_its_number(
    open_game: Open,
    site: Games,  # noqa: F811
    market: psycopg.Connection,
) -> None:
    ask(site, market, "bounce")
    page = open_game(SMALL_PHONE)
    card = me(site).question.card
    seen = page.locator(".row.answer .cell.is-percent b").all_inner_texts()
    shown = [number for slot in me(site).rows for number in card.cells[slot]]
    assert len(seen) == len(shown) == 10
    for text, number in zip(seen, shown, strict=True):
        assert re.search(r"\d+\.\d", text).group() == f"{abs(number) / 10:.1f}"
        assert ("+" in text, "\u2212" in text or "-" in text) == (number > 0, number < 0)
