"""One stock, opened: the long chart, the clues and the order, in a real browser."""

import psycopg
import pytest
from clicks import (
    COMPUTER,
    IPHONE,
    IPHONE_LARGE,
    SMALL_PHONE,
    Open,
    click,
    me,
    on_day,
    open_stock,
    order,
    start,
)
from made_up_market import HISTORY, NAMES, cents, date_of
from playwright.sync_api import Browser, expect

from stock_app.game import Games


LOG = """() => { window.log = []; for (const n of ['touchstart','touchend','touchcancel','pointerdown','pointerup','pointercancel','click','contextmenu','scroll','resize'])
 window.addEventListener(n, e => window.log.push(n + ' ' + e.target.nodeName + ' ' + (e.target.className ?? '') + ' ' + Math.round(e.clientX ?? -1) + ',' + Math.round(e.clientY ?? -1) + ' @' + Math.round(performance.now())), true) }"""


@pytest.mark.parametrize("mode", ["swipe", "no swipe", "slow swipe", "wait after"])
def test_finger(browser: Browser, address: str, mode: str) -> None:
    phone = browser.new_context(
        viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
    )
    page = phone.new_page()
    page.goto(address)
    start(page)
    open_stock(page)
    page.locator(".times button", has_text="1W").tap()
    box = page.locator(".chart").bounding_box()
    assert box
    finger = phone.new_cdp_session(page)

    def touch(kind: str, x: float | None = None) -> None:
        points = [] if x is None else [{"x": box["x"] + x, "y": box["y"] + 90}]
        finger.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    page.evaluate(LOG)
    if mode != "no swipe":
        touch("touchStart", 150)
        for x in range(140, 0, -10):
            touch("touchMove", x)
            if mode == "slow swipe":
                page.wait_for_timeout(30)
        touch("touchEnd")
    if mode == "wait after":
        page.wait_for_timeout(2000)
    trade = page.get_by_role("button", name="Trade")
    print("RESULT", mode, browser.version, trade.bounding_box(), page.evaluate("[innerWidth, innerHeight, visualViewport.scale, visualViewport.offsetTop, visualViewport.pageTop, scrollY]"))
    for number in (1, 2):
        page.evaluate("window.log.push('--- tap')")
        trade.tap()
        page.wait_for_timeout(1500)
        opened = page.get_by_label("How many shares").count()
        print("RESULT", mode, "tap", number, "opened", opened)
        if opened:
            break
    print("RESULT", mode, page.evaluate("window.log"))
    phone.close()
