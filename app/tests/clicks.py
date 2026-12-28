"""What a player does on the screens, for the tests in the browser."""

from collections.abc import Callable, Sequence

from fastapi import FastAPI
from playwright.sync_api import Page, expect
from psycopg_pool import ConnectionPool
from stock_engine.play import Order

from stock_app.game import Games, MovedError
from stock_app.position import Position
from stock_app.progress import Progress
from stock_app.web import create_app

PHONE, SMALL_PHONE, COMPUTER = (390, 844), (320, 568), (1280, 800)
# What is left of the screen of a real iPhone, between the bars of the browser
IPHONE_LARGE, IPHONE = (428, 733), (390, 660)
# On these days a player who only skips taps the button. It stops where the Joker asks.
SKIPS = (1, 4, 9, 11, 16, 21, 26)
Open = Callable[..., Page]


def click(page: Page, name: str) -> None:
    page.get_by_role("button", name=name).click()


def go_on(page: Page) -> None:
    """The home page comes first. With an open level, one tap leads back to it."""
    expect(page.get_by_text("Loading...")).to_have_count(0, timeout=30_000)
    button = page.get_by_role("button", name="Continue level")
    if button.count():
        button.click()
        expect(button).to_have_count(0)


def reload(page: Page) -> None:
    page.reload()
    go_on(page)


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


class KnowsAll(Games):
    """The real game, and its player answers every question of the Joker right, at once.

    For the tests about something else. The questions have their own tests.
    """

    def start(self, player: str, step: int, game: int = 1) -> Position:
        return self._solve(player, super().start(player, step, game))

    def play(
        self, player: str, step: int, day: int, orders: Sequence[Order], game: int = 1
    ) -> Position:
        return self._solve(player, super().play(player, step, day, orders, game))

    def skip(self, player: str, step: int, day: int, game: int = 1) -> Position:
        return self._solve(player, super().skip(player, step, day, game))

    def _solve(self, player: str, now: Position) -> Position:
        if now.question is None:
            return now
        try:
            return self.answer(player, now.step, now.day, now.question.answer, now.game)
        except MovedError:  # Another click of this player was faster.
            after = self.position(player)
            assert after
            return after


def to_the_end(games: Games, player: str, step: int, game: int = 1) -> Position:
    """Skips from the day of today until the level is over."""
    now = games.start(player, step, game)
    while not now.finished:
        now = games.skip(player, step, now.day, game)
    return now


def app_in_order(pool: ConnectionPool) -> FastAPI:
    """The server without chance and without questions."""
    return create_app(Progress(pool), pool, KnowsAll(pool, in_order))
