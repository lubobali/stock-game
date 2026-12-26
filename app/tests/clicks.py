"""What a player does on the screens, for the tests in the browser."""

from collections.abc import Callable

from fastapi import FastAPI
from playwright.sync_api import Page, expect
from psycopg_pool import ConnectionPool

from stock_app.game import Games, Position
from stock_app.progress import Progress
from stock_app.web import create_app

PHONE, SMALL_PHONE, COMPUTER = (390, 844), (320, 568), (1280, 800)
# What is left of the screen of a real iPhone, between the bars of the browser
IPHONE_LARGE, IPHONE = (428, 733), (390, 660)
Open = Callable[[tuple[int, int]], Page]


def click(page: Page, name: str) -> None:
    page.get_by_role("button", name=name).click()


def on_day(page: Page, day: int) -> None:
    expect(page.locator("#screen .money")).to_contain_text(f"day {day} of 30")


def order(page: Page, stock: str, side: str, shares: int | str) -> None:
    """`shares` is a number, or the button "Half" or "Max"."""
    page.locator(".row", has_text=stock).click()
    if (trade := page.get_by_role("button", name="Trade", exact=True)).is_visible():
        trade.click()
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


def open_stock(page: Page, number: int = 0) -> None:
    """With the chart, which comes a moment later."""
    page.locator(".row").nth(number).click()
    expect(page.locator(".times button").first).to_be_visible()


def in_order(count: int) -> int:
    """Instead of chance: always the first one. So a test knows the set and the rows."""
    return 0


def app_in_order(pool: ConnectionPool) -> FastAPI:
    """The server without chance. Waiting with cash is allowed."""
    return create_app(Progress(pool), pool, first_buy=0, pick=in_order)
