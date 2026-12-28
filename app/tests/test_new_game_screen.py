"""Game Over, "You won" and a new game, in a real browser."""

import psycopg
import pytest
from axe_playwright_python.sync_playwright import Axe
from clicks import COMPUTER, IPHONE, SKIPS, SMALL_PHONE, Open, click, me, on_day
from playwright.sync_api import Browser, Page, expect
from test_hearts import bots
from test_new_game import five_levels, play

from stock_app.game import Games

__all__ = ["five_levels"]  # A fixture. Pytest finds it by its name.


FITS = """() => document.documentElement.scrollWidth <= innerWidth
    && [...document.querySelectorAll(".card, .level, .over, .quote")]
        .every((box) => box.scrollWidth <= box.clientWidth + 1)"""


def almost(games: Games, last: int, game: int = 1) -> None:
    """Every level before `last` is finished, and `last` is on day 26."""
    for step in range(1, last):
        play(games, step, game, "me")
    games.start("me", last, game)
    for day in SKIPS[:-1]:
        games.skip("me", last, day, game)


@pytest.fixture
def last_day(games: Games, five_levels: psycopg.Connection, open_game: Open) -> Page:
    """The next click loses the last heart."""
    almost(games, 3)
    return open_game(IPHONE)


def test_the_last_heart_brings_game_over_and_a_new_game(last_day: Page, games: Games) -> None:
    page = last_day
    click(page, "Skip 4 days")
    expect(page.locator(".breaking")).to_contain_text("You lost a life")
    page.locator(".breaking").click()
    expect(page.locator(".game-over")).to_contain_text("Over")
    expect(page.locator(".game-over")).to_contain_text("The market got you this time")
    page.locator(".game-over").click()
    expect(page.locator("#alerts")).to_be_empty()
    end = page.get_by_role("region", name="The end of this game")
    expect(end).to_contain_text("You lost your last life in level 1.")
    expect(page.get_by_role("region", name="You lost a life")).to_be_visible()
    expect(page.get_by_role("button", name="level 1")).to_have_count(0)
    click(page, "New game")
    on_day(page, 1)
    expect(page.locator(".money")).to_contain_text("Level 1")
    expect(page.locator("#screen .lives").first).to_have_accessible_name("3 of 3 lives")
    assert (me(games).game, me(games).step, me(games).level) == (2, 1, 4)
    click(page, "Next day")
    on_day(page, 2)
    click(page, "Skip 2 days")
    on_day(page, 4)
    page.locator(".row").first.click()
    expect(page.locator(".times button").first).to_be_visible()  # The chart knows the game too.


def test_game_over_comes_without_a_tap(last_day: Page) -> None:
    click(last_day, "Skip 4 days")
    expect(last_day.locator(".game-over")).to_be_visible(timeout=6_000)
    expect(last_day.locator("#alerts")).to_be_empty(timeout=8_000)


def test_the_home_screen_offers_a_new_game(
    games: Games, five_levels: psycopg.Connection, open_game: Open
) -> None:
    for step in (1, 2, 3):
        play(games, step, player="me")
    page = open_game(IPHONE)
    expect(page.get_by_role("region", name="The end of this game")).to_contain_text("Game Over")
    expect(page.locator("#alerts")).to_be_empty()
    expect(page.get_by_role("button", name="New game")).to_be_in_viewport(ratio=1)
    click(page, "New game")
    on_day(page, 1)


def test_a_player_who_wins_can_play_again(
    games: Games, five_levels: psycopg.Connection, open_game: Open
) -> None:
    for level in range(1, 6):
        bots(five_levels, 1, 1, 1, 1, level=level)
    almost(games, 5)
    page = open_game(IPHONE)
    click(page, "Skip 4 days")
    end = page.get_by_role("region", name="The end of this game")
    expect(end).to_contain_text("You won!")
    expect(end).to_contain_text("All 5 levels passed, and you still have 3 of 3 lives.")
    expect(page.locator("#alerts")).to_be_empty()
    click(page, "New game")
    on_day(page, 1)
    expect(page.locator(".same-stocks")).to_contain_text("Practice: seen before")


def test_an_older_result_does_not_say_game_over(
    games: Games, five_levels: psycopg.Connection, open_game: Open
) -> None:
    for step in (1, 2, 3):
        play(games, step, player="me")
    page = open_game(IPHONE)
    click(page, "My scores")
    page.locator(".level").first.click()
    expect(page.get_by_role("region", name="You lost a life")).to_be_visible()
    expect(page.get_by_role("region", name="The end of this game")).to_have_count(0)


def test_my_scores_has_all_games(
    games: Games, five_levels: psycopg.Connection, open_game: Open
) -> None:
    for step in (1, 2, 3):
        play(games, step, player="me")
    games.start("me", 1, 2)
    page = open_game(IPHONE)
    click(page, "My scores")
    expect(page.get_by_role("heading", name="My scores: game 2")).to_be_visible()
    page.locator(".games .level", has_text="Game 1").click()
    expect(page.get_by_role("heading", name="My scores: game 1")).to_be_visible()
    expect(page.locator(".games")).to_contain_text("Game Over")
    page.locator(".levels:not(.games) .level", has_text="life lost").nth(1).click()
    expect(page.get_by_text("Level 1, day 30 of 30")).to_be_visible()
    click(page, "My scores")
    expect(page.get_by_role("heading", name="My scores: game 1")).to_be_visible()
    click(page, "Continue level 1")
    on_day(page, 1)


@pytest.mark.parametrize("font", ["ui-rounded, system-ui", "Verdana, DejaVu Sans"])
@pytest.mark.parametrize("size", [SMALL_PHONE, IPHONE, COMPUTER])
def test_everything_fits(
    games: Games,
    five_levels: psycopg.Connection,
    open_game: Open,
    size: tuple[int, int],
    font: str,
) -> None:
    almost(games, 3)
    page = open_game(size)
    page.evaluate("font => { document.body.style.fontFamily = font }", font)
    click(page, "Skip 4 days")
    page.locator(".breaking").click()
    expect(page.locator(".quote")).to_be_in_viewport(ratio=1)
    page.wait_for_timeout(2_700)
    assert page.evaluate(FITS)
    page.locator(".game-over").click()
    assert page.evaluate(FITS)
    found = Axe().run(page)
    assert found.violations_count == 0, found.generate_report()
    click(page, "New game")
    on_day(page, 1)
    click(page, "My scores")
    expect(page.locator(".games")).to_be_visible()
    assert page.evaluate(FITS)
    found = Axe().run(page)
    assert found.violations_count == 0, found.generate_report()


def test_without_movement_the_words_are_there(
    games: Games, five_levels: psycopg.Connection, browser: Browser, address: str
) -> None:
    almost(games, 3)
    page = browser.new_context(reduced_motion="reduce").new_page()
    page.goto(address)
    click(page, "Continue level")
    click(page, "Skip 4 days")
    page.locator(".breaking").click()
    expect(page.locator(".over")).to_be_visible()
    assert page.evaluate("document.getAnimations().length") == 0
    page.close()


def test_an_older_result_has_no_joker_and_old_rules_no_verdict(
    games: Games, five_levels: psycopg.Connection, open_game: Open
) -> None:
    bots(five_levels, 1, 1, 1, 1, level=1)
    play(games, 1, player="me")
    page = open_game(IPHONE)
    click(page, "My scores")
    page.locator(".level").first.click()
    expect(page.get_by_text("Level 1 passed!")).to_be_visible()
    expect(page.get_by_text("Not bad...")).to_have_count(0)
    five_levels.execute("DELETE FROM game.questions")
    five_levels.execute("UPDATE game.level_starts SET rules = 1")
    five_levels.execute("UPDATE game.level_results SET passed = NULL")
    page.reload()
    expect(page.get_by_role("button", name="New game")).to_be_visible()
    expect(page.get_by_text("new rules")).to_have_count(0)
    expect(page.get_by_text("levels passed")).to_have_count(0)
    click(page, "My scores")
    page.locator(".levels .level").first.click()
    result = page.get_by_role("region", name="Your result")
    expect(result).to_contain_text("Played by older rules")
    expect(result).to_contain_text("$10,000.00 You finished 1st, ahead of all 4 bots.")
    expect(page.get_by_role("button", name="New game")).to_be_visible()


@pytest.mark.parametrize(("level", "need"), [(1, "2 bots"), (3, "all 4 bots"), (4, "all 4 bots")])
def test_the_joker_names_the_next_goal(
    games: Games, five_levels: psycopg.Connection, open_game: Open, level: int, need: str
) -> None:
    for one in range(1, level + 1):
        bots(five_levels, 1, 1, 1, 1, level=one)
    almost(games, level)
    page = open_game(IPHONE)
    click(page, "Skip 4 days")
    expect(page.get_by_text(f"In level {level + 1} you must beat {need}.")).to_be_visible()


def test_level_4_needs_all_bots(
    games: Games, five_levels: psycopg.Connection, open_game: Open
) -> None:
    for level in (1, 2, 3):
        bots(five_levels, 1, 1, 1, 1, level=level)
    bots(five_levels, 1, 1, 1, 1_100_000, level=4)
    almost(games, 4)
    page = open_game(IPHONE)
    click(page, "Skip 4 days")
    expect(page.locator(".breaking")).to_contain_text(
        "You finished 2nd, ahead of 3 bots. You needed all 4."
    )
