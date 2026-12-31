"""Behind the game: every number is counted, or it is the one that was measured and saved."""

import ast
import json

import psycopg
import pytest
from axe_playwright_python.sync_playwright import Axe
from build_library import CREATE
from clicks import COMPUTER, PHONE, SMALL_PHONE, Open
from fastapi.testclient import TestClient
from made_up_market import PIPELINE
from playwright.sync_api import expect
from psycopg_pool import ConnectionPool
from run_coach_cases import ANSWERS, read_answers
from run_teacher_cases import read_answers as read_teacher

from stock_app.behind import SAVED, show_behind
from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.web import create_app

WIDER = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
# Every text of the picture has room in its box.
CUT_OFF = """[...document.querySelectorAll(".box, .under li, .shields li, .runs li, h3")]
    .filter((one) => one.scrollWidth > one.clientWidth + 1).map((one) => one.textContent)"""
# No part of the picture lies on another one.
ON_TOP = """(() => {
    const parts = [...document.querySelectorAll(".zone, .proof")];
    const place = (one) => one.getBoundingClientRect();
    const touch = (a, b) => a.left < b.right && b.left < a.right
        && a.top < b.bottom && b.top < a.bottom;
    return parts.flatMap((a, at) => parts.slice(at + 1)
        .filter((b) => touch(place(a), place(b))).map((b) => [a.ariaLabel, b.ariaLabel]));
})()"""
# Read by hand after each run (evals/README.md).
UNTRUE = {1: 1, 2: 1, 3: 0, 4: 0}


def names_of_the_checks() -> dict[int, list[str]]:
    """The checks of both gates, from the code of the pipeline. Importing it would need Spark."""
    texts, gates = {}, {}
    for part in ast.parse((PIPELINE / "checks.py").read_text()).body:
        if isinstance(part, ast.Assign) and isinstance(part.value, ast.Constant):
            texts[part.targets[0].id] = part.value.value
        elif isinstance(part, ast.Assign) and isinstance(part.value, ast.Tuple):
            gates[part.targets[0].id] = [texts[one.id] for one in part.value.elts]
    return {1: gates["STOCK_CHECKS"], 2: gates["LEVEL_CHECKS"]}


def test_the_saved_checks_are_the_ones_of_the_pipeline() -> None:
    saved = json.loads(SAVED.read_text())["checks"]
    for gate, names in names_of_the_checks().items():
        assert [one["name"] for one in saved if one["gate"] == gate] == names
    assert len(saved) == 9
    assert all(one["real"] == 0 and one["broken"] > 0 for one in saved)


def test_the_saved_steps_are_the_ones_of_the_job() -> None:
    job = (PIPELINE.parents[2] / "databricks.yml").read_text().split("    price_job:")[1]
    assert json.loads(SAVED.read_text())["tasks"] == job.split("    ai_job:")[0].count(
        "\n        - task_key"
    )


def test_the_tests_of_the_coach_are_the_saved_answers() -> None:
    saved = json.loads(SAVED.read_text())["coach"]
    counted = []
    for number, file in ANSWERS.items():
        mine = [one for one in read_answers(file) if one.way == "whole level"]
        shown = sum(one.wrong is None for one in mine)
        counted.append({"games": len(mine), "shown": shown, "untrue": UNTRUE[number]})
    teacher = read_teacher()
    shown = sum(one.wrong is None for one in teacher)
    counted.append({"games": len(teacher), "shown": shown, "untrue": UNTRUE[4]})
    assert saved == counted


def test_the_database_is_counted_now(market: psycopg.Connection) -> None:
    """3 levels with 5 stocks, 91 days of prices and 30 days of clues. No old moments yet."""
    live = show_behind(market).live
    assert (live.levels, live.prices, live.clues) == (3, 3 * 5 * 91, 3 * 5 * 30)
    assert (live.moments, live.bot_games, live.answers) == (0, 12, 12 * 29)
    market.execute(CREATE)
    numbers = "1, 1, 1, 1, 1, 1, 1, 1, '{}', '[1,1,1,1,1,1,1]'"
    for prices in ("prices-1", "old"):
        market.execute(
            "INSERT INTO market.versions (version) VALUES (%s) ON CONFLICT DO NOTHING", [prices]
        )
        market.execute(
            "INSERT INTO market.examples VALUES"
            f" (%s, 'MADE', 'Made', '2019-01-02', '2019-02-02', {numbers})",
            [prices],
        )
    assert show_behind(market).live.moments == 1


def test_without_prices_the_page_still_opens(market: psycopg.Connection) -> None:
    market.execute("UPDATE market.live SET version = NULL")
    assert show_behind(market).live is None


def test_only_with_a_login(pool: ConnectionPool, games: Games) -> None:
    page = TestClient(create_app(Progress(pool), pool, games))
    assert page.get("/api/behind").status_code == 401
    assert page.get("/api/behind", headers={"X-Forwarded-User": "me"}).status_code == 200


@pytest.mark.parametrize("size", [SMALL_PHONE, PHONE, COMPUTER])
def test_the_page(open_game: Open, size: tuple[int, int]) -> None:
    page = open_game(size)
    page.get_by_role("button", name="Behind the game").click()
    zones = {
        "Batch ETL pipeline · Medallion architecture": (
            7,
            ("100 CSV files", "Gate 1", "6 checks", "3 levels", "Gate 2", "3 checks"),
        ),
        "4 AI bots play the game": (4, ("played before you", "12 games, 348 saved answers")),
        "Serving layer": (3, ("the live game", "pgvector", "Databricks App")),
        "The Joker finds a similar moment": (4, ("RAG", "Vector search", "Guardrails")),
        "“Why did I lose?”": (4, ("grounded LLM", "gpt-oss-120b", "1 retry, then template")),
        "Governance & DataOps": (4, ("Unity Catalog", "5 tasks", "Asset Bundle")),
    }
    for name, (boxes, texts) in zones.items():
        zone = page.get_by_role("region", name=name)
        expect(zone.get_by_role("listitem")).to_have_count(boxes)
        for text in texts:
            expect(zone).to_contain_text(text)
    broken = page.get_by_role("region", name="Data quality testing")
    expect(broken).to_contain_text("9 of 9 checks caught the bad data I planted in a test copy.")
    for path, first, last in (
        ("Bad prices stop before gold", "6 of 6 caught it", "never built"),
        ("Bad levels stop before the game", "3 of 3 caught it", "got nothing bad"),
    ):
        boxes = broken.get_by_role("list", name=path).get_by_role("listitem")
        expect(boxes).to_have_count(3)
        expect(boxes.nth(1)).to_contain_text(first)
        expect(boxes.nth(2)).to_contain_text(last)
    expect(
        broken.get_by_role("list", name="Checks of gate 1").get_by_role("listitem")
    ).to_have_text(["Columns", "Missing days", "Price limits", "Daily range", "Volume", "Splits"])
    expect(
        broken.get_by_role("list", name="Checks of gate 2").get_by_role("listitem")
    ).to_have_text(["Level setup", "Level prices", "Clues"])
    logo = page.locator(".built-on img")
    expect(logo).to_be_visible()
    assert logo.evaluate("one => one.complete && one.naturalWidth > 0")
    expect(page.locator(".built-on")).to_have_text("Databricks · How I built it")
    evals = page.get_by_role("region", name="LLM evals")
    expect(evals).to_contain_text("80 test cases, locked before each run. All runs published.")
    for text in (
        "9/20 passed guardrails1 hallucination",
        "20/20 passed guardrails1 hallucination",
        "13/20 passed guardrails0 hallucinations",
        "18/20 passed guardrails0 hallucinations",
        "Run 4 is a new version for wrong Joker answers.",
    ):
        expect(evals).to_contain_text(text)
    credit = page.locator("#screen .small-print", has_text="TradingView Lightweight Charts")
    expect(credit.get_by_role("link")).to_have_attribute("href", "https://www.tradingview.com/")
    assert page.evaluate(CUT_OFF) == []
    words = f" {page.locator('#screen').inner_text().lower()} "
    assert " we " not in words
    assert " our " not in words
    assert page.evaluate(ON_TOP) == []
    assert page.evaluate(WIDER) == 0
    assert page.evaluate("scrollY") == 0
    assert Axe().run(page).violations_count == 0
    page.get_by_role("button", name="Home screen").click()
    expect(page.get_by_role("button", name="Behind the game")).to_be_visible()


def test_without_prices_the_screen_has_no_empty_numbers(
    open_game: Open, market: psycopg.Connection
) -> None:
    page = open_game()
    market.execute("UPDATE market.live SET version = NULL")
    page.get_by_role("button", name="Behind the game").click()
    expect(page.get_by_role("region", name="Batch ETL pipeline")).to_contain_text(
        "251,200 raw rows"
    )
    for word in ("NaN", "undefined", "null"):
        expect(page.locator("#screen")).not_to_contain_text(word)
