"""The screen after a wrong answer, when the level goes on."""

import psycopg
import pytest
from axe_playwright_python.sync_playwright import Axe
from clicks import COMPUTER, IPHONE, SMALL_PHONE, Open, click, me, on_day
from playwright.sync_api import Page, expect
from test_card_screen import FITS, answer, ask, name, site

from stock_app.game import Games

__all__ = ["site"]


def lives(page: Page, left: int) -> None:
    expect(page.locator("#screen .lives").first).to_have_accessible_name(f"{left} of 3 lives")


@pytest.mark.parametrize("size", [SMALL_PHONE, IPHONE, COMPUTER])
def test_a_wrong_answer_and_then_the_same_day_goes_on(
    open_game: Open, site: Games, market: psycopg.Connection, size: tuple[int, int]
) -> None:
    case = ask(site, market, "bounce")
    day, mine = me(site).day, me(site).portfolio
    page = open_game(size)
    asked = []
    page.on("request", lambda request: asked.append(request.url))
    answer(page, "A")
    expect(page.locator(".breaking")).to_contain_text("Your answer to the Joker was wrong.")
    page.locator(".breaking").click()
    expect(page.locator("#alerts")).to_be_empty()
    lives(page, 2)
    box = page.get_by_role("region", name=f"It was {name(case.answer)}")
    expect(box).to_contain_text(f"You said {name('A')}.")
    expect(box).to_contain_text("A bounce is a rise after a fall.")
    gone = page.locator(".life-gone")
    expect(gone).to_contain_text("You lost a life. You have 2 left.")
    expect(gone).to_contain_text("You keep your stocks, and the level goes on.")
    expect(page.get_by_role("region", name="From the past")).to_have_count(0)
    assert not [url for url in asked if "example" in url]  # Only a right answer gets one.
    assert page.evaluate(FITS)
    found = Axe().run(page).response["violations"]
    assert not found, found
    click(page, "Now trade")
    on_day(page, day)
    expect(page.locator(".row.own")).to_have_count(3)
    assert me(site).portfolio == mine
    click(page, "Next day")
    on_day(page, day + 1)
    lives(page, 2)


def test_a_reload_does_not_give_the_life_back(
    open_game: Open, site: Games, market: psycopg.Connection
) -> None:
    ask(site, market, "bounce")
    page = open_game(IPHONE)
    answer(page, "A")
    expect(page.locator(".life-gone")).to_be_visible()
    page.reload()
    click(page, "Continue level 1") if page.get_by_role("button", name="Continue").count() else None
    lives(page, 2)
    expect(page.get_by_role("button", name="Next day")).to_be_visible()


def test_the_last_life_is_named_and_then_the_game_is_over(
    open_game: Open, site: Games, market: psycopg.Connection
) -> None:
    ask(site, market, "bounce")
    page = open_game(IPHONE)
    left = 3
    while True:
        now = me(site)
        if now.question:
            page.reload()
            bad = next(slot for slot in now.question.card.cells if slot != now.question.answer)
            answer(page, bad)
            page.locator(".breaking").click()
            left -= 1
            if left == 0:
                break
            last = "This is your last one!" if left == 1 else "You have 2 left."
            expect(page.locator(".life-gone")).to_contain_text(last)
            now = me(site)
        if now.finished:
            site.start("me", now.step + 1)
        else:
            site.skip("me", now.step, now.day)
    end = page.get_by_role("region", name="The end of this game")
    expect(end).to_contain_text("You lost your last life in level")
    tries = me(site).step
    expect(end).to_contain_text(
        "Your one try:" if tries == 1 else f"All {tries} tries of this game:"
    )
    expect(page.locator(".life-gone")).to_have_count(0)


def test_a_game_can_be_over_in_the_first_try(
    open_game: Open, site: Games, market: psycopg.Connection
) -> None:
    now = site.start("me", 1)
    while me(site).day < 21:
        now = me(site)
        if now.question:
            bad = next(slot for slot in now.question.card.cells if slot != now.question.answer)
            site.answer("me", 1, now.day, bad)
        site.skip("me", 1, now.day)
    page = open_game(IPHONE)
    click(page, "Continue level 1") if page.get_by_role("button", name="Continue").count() else None
    card = me(site).question.card
    answer(page, next(slot for slot in card.cells if slot != card.answer))
    page.locator(".breaking").click()
    end = page.get_by_role("region", name="The end of this game")
    expect(end).to_contain_text("Your one try:")
