"""The ten new questions in a real browser, on phones and on a computer."""

import re

import psycopg
import pytest
from axe_playwright_python.sync_playwright import Axe
from clicks import COMPUTER, IPHONE, PHONE, SMALL_PHONE, Open, click, in_order, me, reload
from made_up_market import NAMES
from play_card_case import CardCase, ask_case, read_card_cases
from playwright.sync_api import Page, expect
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from stock_app import cards
from stock_app.after import TERMS
from stock_app.game import Games

CASES = {case.kind: case for case in read_card_cases()}
# The made-up market has no moment for these. So their numbers are made up here.
NUMBERS = {
    "uptrend": dict.fromkeys("ABCDE", (123_456, 110_001, 120_010, 130_099)),
    "diversification": dict.fromkeys("ABCDE", ()),
    "weekly return": dict.fromkeys("ABCDE", ((1, 1, -1, 1, 1), 123_456, 110_001)),
}
MOVES = dict.fromkeys("ABCDE", (1_010, 2_020, -13_456, 3_030, 4_040))
FITS = """() => document.documentElement.scrollWidth <= innerWidth
    && [...document.querySelectorAll(".card, .row, .cell, .rule, .go")]
        .every((box) => box.scrollWidth <= box.clientWidth + 1)"""


@pytest.fixture
def site(games: Games, pool: ConnectionPool) -> Games:
    return Games(pool, in_order)


def ask(site: Games, market: psycopg.Connection, kind: cards.Kind) -> CardCase:
    """This question waits for the player of the page."""
    case = CASES[kind]
    ask_case(site, market, case, "me")
    if kind in NUMBERS:
        words = cards.WORDS[kind]
        words = words._replace(question=words.question.replace("{company}", str(case.company)))
        card = cards.Card(
            kind, words, NUMBERS[kind], case.answer, company=case.company, moves=MOVES
        )
        saved = [Jsonb(cards.save(card))]
        market.execute("UPDATE game.questions SET card = %s WHERE given IS NULL", saved)
    return case


def name(slot: str) -> str:
    return NAMES["ABCDE".index(slot)]


def chart_is_drawn(page: Page) -> None:
    """The first date is placed last. The page allows no code from outside, so we only look."""
    expect(page.locator(".chart-label").first).to_have_attribute("style", re.compile("left"))


def answer(page: Page, slot: str) -> None:
    page.locator(".row.answer", has_text=name(slot)).click()
    click(page, f"Answer: {name(slot)}")


@pytest.mark.parametrize("kind", cards.WORDS)
def test_the_card_and_its_explanation(
    open_game: Open, site: Games, market: psycopg.Connection, kind: cards.Kind
) -> None:
    case = ask(site, market, kind)
    page = open_game(SMALL_PHONE)
    box = page.get_by_role("region", name="The Joker's question")
    words = me(site).question.card.words
    expect(box.get_by_role("heading", name=words.name, exact=True)).to_be_visible()
    expect(box).to_contain_text(words.question.replace("**", ""))
    expect(box).to_contain_text(words.hint)
    expect(page.locator(".row.answer")).to_have_count(3 if kind == "concentration" else 5)
    first = page.locator(".row.answer").first
    for column in words.columns:
        expect(first).to_contain_text(column.title)
    assert page.evaluate(FITS)
    assert Axe().run(page).violations_count == 0
    answer(page, case.answer)
    told = page.get_by_role("region", name=f"Right! It is {name(case.answer)}.")
    expect(told).to_contain_text(TERMS[kind].replace("**", ""))
    assert page.evaluate(FITS)
    assert Axe().run(page).violations_count == 0
    click(page, "Now trade")
    expect(page.locator(".to-trade")).to_have_count(5)


@pytest.mark.parametrize("size", [PHONE, IPHONE, COMPUTER, SMALL_PHONE])
def test_the_chart_has_three_dots_and_no_price(
    open_game: Open, site: Games, market: psycopg.Connection, size: object
) -> None:
    ask(site, market, "price chart")
    page = open_game(size)
    chart = page.get_by_role("img", name="A price chart without a name.")
    expect(chart).to_have_attribute(
        "aria-label",
        "A price chart without a name. From 3 months ago to 1 month ago the price went down."
        " From 1 month ago to today it went down.",
    )
    expect(chart.locator(".mark")).to_have_count(3)
    expect(chart).not_to_contain_text("$")
    chart_is_drawn(page)
    left, middle, right = (one.bounding_box() for one in chart.locator(".chart-label").all())
    around = chart.bounding_box()
    assert around["x"] <= left["x"]
    assert left["x"] + left["width"] < middle["x"]
    assert middle["x"] + middle["width"] < right["x"]
    assert right["x"] + right["width"] <= around["x"] + around["width"]


def test_the_chart_never_covers_the_button(
    open_game: Open, site: Games, market: psycopg.Connection
) -> None:
    ask(site, market, "price chart")
    page = open_game(SMALL_PHONE)
    chart_is_drawn(page)
    over = """() => {
        const button = document.querySelector("#buttons").getBoundingClientRect();
        const label = document.querySelector(".chart-label").getBoundingClientRect();
        scrollBy(0, label.top - button.top - 20);
        const at = document.querySelector(".chart-label").getBoundingClientRect();
        const top = document.elementFromPoint(at.x + 5, at.y + at.height / 2);
        return Boolean(top.closest("#buttons"));
    }"""
    assert page.evaluate(over)


def test_a_wrong_answer_explains_both_stocks(
    open_game: Open, site: Games, market: psycopg.Connection
) -> None:
    ask(site, market, "bounce")
    page = open_game(IPHONE)
    answer(page, "A")
    box = page.get_by_role("region", name="It was Willow Foods")
    expect(box).to_contain_text("You said Harbor Coffee.")
    expect(box).to_contain_text("Willow Foods fell 15.6% in the last month, but rose 0.7%")
    expect(box).to_contain_text("Harbor Coffee fell 12.6% in the last month, and fell 9.0%")
    expect(box).to_contain_text("A bounce is a rise after a fall.")
    assert page.evaluate(FITS)


def test_it_works_with_the_keyboard_only(
    open_game: Open, site: Games, market: psycopg.Connection
) -> None:
    case = ask(site, market, "volatility")
    page = open_game(COMPUTER)
    row = page.locator(".row.answer", has_text=name(case.answer))
    row.focus()
    page.keyboard.press("Enter")
    expect(row).to_be_focused()
    expect(row).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name=f"Answer: {name(case.answer)}").focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("region", name="Right!")).to_be_visible()


def test_a_reload_keeps_the_question(
    open_game: Open, site: Games, market: psycopg.Connection
) -> None:
    ask(site, market, "pullback")
    page = open_game(IPHONE)
    expect(page.get_by_role("heading", name="Pullback")).to_be_visible()
    reload(page)
    expect(page.get_by_role("heading", name="Pullback")).to_be_visible()
    expect(page.get_by_role("button", name="Next day")).to_have_count(0)
