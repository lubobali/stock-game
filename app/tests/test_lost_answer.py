"""The internet breaks right after an answer. The game saved it, so the page still explains it."""

import psycopg
import pytest
from clicks import IPHONE, Open, click, me, on_day, reload
from playwright.sync_api import Page, Route, expect
from test_card_screen import answer, ask, name, site

from stock_app.game import Games

__all__ = ["site"]


def lose_the_reply(page: Page) -> None:
    """The answer reaches the game, but nothing comes back."""

    def lost(route: Route) -> None:
        route.fetch()
        route.abort()

    page.route("**/api/answer", lost)


def failed(page: Page) -> None:
    expect(page.get_by_text("No answer from the game.")).to_be_visible()


@pytest.mark.parametrize("again", ["button", "reload"])
def test_a_wrong_answer_is_explained(
    open_game: Open, site: Games, market: psycopg.Connection, again: str
) -> None:
    case = ask(site, market, "bounce")
    day = me(site).day
    page = open_game(IPHONE)
    lose_the_reply(page)
    answer(page, "A")
    failed(page)
    click(page, "Try again") if again == "button" else reload(page)
    expect(page.locator(".life-gone")).to_contain_text("You lost a life. You have 2 left.")
    expect(page.get_by_role("region", name=f"It was {name(case.answer)}")).to_be_visible()
    page.locator(".breaking").click()
    click(page, "Why was it wrong?")
    expect(page.locator(".says-it")).to_be_visible()
    click(page, "Now trade")
    on_day(page, day)
    reload(page)  # Once is enough.
    expect(page.get_by_role("button", name="Next day")).to_be_visible()


@pytest.mark.parametrize("again", ["button", "reload"])
def test_a_right_answer_is_explained(
    open_game: Open, site: Games, market: psycopg.Connection, again: str
) -> None:
    case = ask(site, market, "bounce")
    page = open_game(IPHONE)
    lose_the_reply(page)
    answer(page, case.answer)
    failed(page)
    click(page, "Try again") if again == "button" else reload(page)
    expect(page.get_by_text(f"Right! It is {name(case.answer)}.")).to_be_visible()
    expect(page.get_by_role("region", name="From the past")).not_to_contain_text("I look for")
    expect(page.get_by_text("Loading...")).to_have_count(0)
    click(page, "Now trade")
    expect(page.get_by_role("button", name="Next day")).to_be_visible()


@pytest.mark.parametrize("again", ["button", "reload"])
def test_an_answer_that_never_arrived_is_asked_again(
    open_game: Open, site: Games, market: psycopg.Connection, again: str
) -> None:
    ask(site, market, "bounce")
    page = open_game(IPHONE)
    page.route("**/api/answer", lambda route: route.abort())
    answer(page, "A")
    failed(page)
    click(page, "Try again") if again == "button" else reload(page)
    expect(page.locator(".row.answer")).to_have_count(5)
    expect(page.locator(".life-gone")).to_have_count(0)
    assert me(site).question is not None


def test_an_old_explanation_never_comes_on_another_day(
    open_game: Open, site: Games, market: psycopg.Connection
) -> None:
    ask(site, market, "bounce")
    page = open_game(IPHONE)
    lose_the_reply(page)
    answer(page, "A")
    failed(page)
    now = me(site)
    site.play("me", now.step, now.day, [])  # In another window
    click(page, "Try again")
    on_day(page, now.day + 1)
    expect(page.locator(".life-gone")).to_have_count(0)
    expect(page.get_by_role("button", name="Next day")).to_be_visible()
