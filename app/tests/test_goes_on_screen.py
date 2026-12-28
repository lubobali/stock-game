"""The screen after a wrong answer, when the level goes on."""

import psycopg
import pytest
from axe_playwright_python.sync_playwright import Axe
from clicks import COMPUTER, IPHONE, SMALL_PHONE, Open, click, me, on_day, reload
from playwright.sync_api import Page, Route, expect
from test_card_screen import FITS, answer, ask, name, site

from stock_app.game import Games
from stock_app.why_wrong import read_why_wrong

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
    reload(page)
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
            reload(page)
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
    card = me(site).question.card
    answer(page, next(slot for slot in card.cells if slot != card.answer))
    page.locator(".breaking").click()
    end = page.get_by_role("region", name="The end of this game")
    expect(end).to_contain_text("Your one try:")


@pytest.mark.parametrize("size", [SMALL_PHONE, IPHONE, COMPUTER])
def test_the_joker_explains_it_while_the_level_goes_on(
    open_game: Open, site: Games, market: psycopg.Connection, size: tuple[int, int]
) -> None:
    ask(site, market, "bounce")
    day = me(site).day
    page = open_game(size)
    answer(page, "A")
    page.locator(".breaking").click()
    click(page, "Why was it wrong?")
    why = read_why_wrong(market, me(site))
    coach = page.get_by_role("region", name="The coach")
    expect(coach).to_contain_text(why.text)
    expect(coach).to_contain_text(f"Tip: {why.tip}")
    expect(coach.locator(".says-it")).to_be_in_viewport(ratio=0.5)
    assert page.evaluate(FITS)
    found = Axe().run(page).response["violations"]
    assert not found, found
    click(page, "Now trade")
    on_day(page, day)
    expect(coach).to_have_count(0)


def test_nobody_waits_for_the_joker(
    open_game: Open, site: Games, market: psycopg.Connection
) -> None:
    ask(site, market, "bounce")
    day = me(site).day
    waiting: list[Route] = []
    page = open_game(IPHONE)
    page.route("**/api/why", waiting.append)
    answer(page, "A")
    page.locator(".breaking").click()
    click(page, "Why was it wrong?")
    expect(page.get_by_text("The Joker looks at your game...")).to_be_visible()
    click(page, "Now trade")
    on_day(page, day)
    waiting[0].fulfill(json={"text": "Too late", "ai": True, "steps": []})
    expect(page.get_by_text("Too late")).to_have_count(0)


def test_after_a_right_answer_there_is_no_such_button(
    open_game: Open, site: Games, market: psycopg.Connection
) -> None:
    case = ask(site, market, "bounce")
    page = open_game(IPHONE)
    answer(page, case.answer)
    expect(page.get_by_role("button", name="Now trade")).to_be_visible()
    expect(page.get_by_text("Why was it wrong?")).to_have_count(0)
