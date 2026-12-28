"""The small text of the level is big enough to read, and all five stocks still fit."""

import pytest
from clicks import IPHONE, IPHONE_LARGE, PHONE, SMALL_PHONE, Open, click, on_day, order, start
from made_up_market import NAMES
from playwright.sync_api import expect

SMALLEST = {
    ".race li": 12.5,
    ".race i": 12,
    ".name > span": 13,
    ".day": 13,
    ".price span": 14,
    ".split": 14,
    ".race-title": 14,
    ".same-stocks": 12,
    ".buttons .small-print": 11,
}
SIZE = "one => parseFloat(getComputedStyle(one).fontSize)"
ONE_LINE = "one => one.getClientRects().length === 1 && one.scrollWidth <= one.clientWidth + 1"
ROOM = """() => document.getElementById("buttons").getBoundingClientRect().top
    - [...document.querySelectorAll(".row")].at(-1).getBoundingClientRect().bottom"""


@pytest.mark.parametrize("size", [PHONE, IPHONE, IPHONE_LARGE])
def test_the_small_text_can_be_read_and_five_stocks_fit(
    open_game: Open, size: tuple[int, int]
) -> None:
    page = open_game(size)
    start(page)
    for where, smallest in SMALLEST.items():
        for one in page.locator(where).all():
            assert one.evaluate(SIZE) >= smallest, where
    assert page.evaluate(ROOM) >= 0
    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight")
    for tile in page.locator(".race li").all():
        assert tile.evaluate(ONE_LINE)
    line = page.locator(".buttons .small-print")
    expect(line).to_be_visible()
    assert line.bounding_box()["height"] < 24  # type: ignore[index]


@pytest.mark.parametrize("size", [SMALL_PHONE, PHONE, IPHONE, IPHONE_LARGE])
def test_a_stock_that_i_own_needs_no_more_room(open_game: Open, size: tuple[int, int]) -> None:
    page = open_game(size)
    start(page)
    order(page, NAMES[0], "Buy", "Max")
    click(page, "Next day")
    on_day(page, 2)
    expect(page.locator(".row.own")).to_have_count(1)
    heights = page.locator(".row").evaluate_all("all => all.map((one) => one.offsetHeight)")
    if size != SMALL_PHONE:  # There a long name of a stock needs two lines.
        assert max(heights) - min(heights) <= 1, heights
    assert page.locator(".to-scores span").bounding_box()["height"] < 30  # type: ignore[index]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
