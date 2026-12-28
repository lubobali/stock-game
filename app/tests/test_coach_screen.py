""" "Why did I lose?" in a real browser."""

import psycopg
import pytest
from clicks import COMPUTER, PHONE, SMALL_PHONE, Open, click, in_order, me
from playwright.sync_api import Page, Route, expect
from psycopg_pool import ConnectionPool

from stock_app.game import Games
from stock_app.review import read_review
from stock_app.talk import own_words


@pytest.fixture
def site(games: Games, pool: ConnectionPool) -> Games:
    return Games(pool, in_order, rules=2)


def lose(page: Page) -> None:
    """The first question: the right answer is Summit Software."""
    click(page, "Play level 1")
    page.locator(".answer", has_text="Harbor Coffee").click()
    click(page, "Answer: Harbor Coffee")
    page.locator(".breaking").click()


def answers(page: Page, **found: object) -> None:
    page.route("**/api/coach", lambda route: route.fulfill(json=found))


@pytest.mark.parametrize("size", [PHONE, SMALL_PHONE, COMPUTER])
def test_our_own_answer(
    open_game: Open, games: Games, market: psycopg.Connection, size: tuple[int, int]
) -> None:
    page = open_game(size)
    lose(page)
    coach = page.get_by_role("region", name="The coach")
    click(page, "Why did I lose?")
    review = read_review(market, me(games), "question", 1)
    expect(coach).to_contain_text(own_words(review))
    expect(coach).to_contain_text("The wrong answer cost you a life.")
    expect(coach).to_contain_text("You said Harbor Coffee, but the right answer was")
    expect(coach).not_to_contain_text("Written by AI")
    expect(coach.get_by_role("button")).to_be_disabled()
    expect(coach.locator(".says-it")).to_be_in_viewport(ratio=0.5)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_the_answer_of_the_ai_with_its_steps(open_game: Open) -> None:
    page = open_game()
    steps = ["look_at_trades", "find_similar_example"]
    answers(page, text="<i>You</i> lost.", ai=True, steps=steps)
    lose(page)
    click(page, "Why did I lose?")
    coach = page.get_by_role("region", name="The coach")
    expect(coach.locator(".steps li")).to_have_text(
        ["✓ Looked at your game", "✓ Searched the old examples"]
    )
    expect(coach).to_contain_text("<i>You</i> lost.")  # Never as HTML
    expect(coach).to_contain_text("Written by AI. Our code checked every number.")


def test_nobody_waits_for_the_coach(open_game: Open) -> None:
    waiting: list[Route] = []
    page = open_game()
    page.route("**/api/coach", waiting.append)
    lose(page)
    click(page, "Why did I lose?")
    expect(page.get_by_text("The Joker looks at your game...")).to_be_visible()
    click(page, "Try level 1 again")
    expect(page.get_by_text("The Joker asks")).to_be_visible()
    waiting[0].fulfill(json={"text": "Too late", "ai": True, "steps": []})
    expect(page.get_by_text("Too late")).to_have_count(0)


def test_after_an_error_i_can_ask_again(open_game: Open) -> None:
    page = open_game()
    page.route("**/api/coach", lambda route: route.fulfill(status=500, json={}))
    lose(page)
    click(page, "Why did I lose?")
    expect(page.get_by_text("No answer now. Please ask again.")).to_be_visible()
    page.unroute("**/api/coach")
    click(page, "Why did I lose?")
    expect(page.get_by_text("You said Harbor Coffee")).to_have_count(2)  # The page and the coach
    expect(page.locator("#message")).to_be_hidden()


def test_a_passed_level_has_no_coach(open_game: Open, games: Games) -> None:
    now = games.start("me", 1)
    while not now.finished:
        if now.question:
            now = games.answer("me", 1, now.day, now.question.answer)
        now = games.skip("me", 1, now.day)
    page = open_game()
    click(page, "My scores")
    page.locator(".level").first.click()
    expect(page.get_by_text("Level 1 passed!")).to_be_visible()
    expect(page.get_by_text("Why did I lose?")).to_have_count(0)
