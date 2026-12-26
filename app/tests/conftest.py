from collections.abc import Iterator
from socket import socket
from threading import Thread
from time import sleep

import psycopg
import pytest
import uvicorn
from clicks import PHONE, KnowsAll, Open, in_order
from local_postgres import local_postgres
from made_up_market import add_ai_results, add_prices, create_market
from playwright.sync_api import Browser, Page, expect, sync_playwright
from psycopg_pool import ConnectionPool

from stock_app.database import open_pool
from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.rules import FIRST_BUY
from stock_app.web import create_app


@pytest.fixture(scope="session")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, str]]:
    with local_postgres(tmp_path_factory.mktemp("postgres") / "data") as settings:
        yield settings


@pytest.fixture
def pool(settings: dict[str, str]) -> Iterator[ConnectionPool]:
    with open_pool(settings) as pool:
        yield pool


@pytest.fixture
def progress(pool: ConnectionPool) -> Progress:
    """Progress in a real database that is empty before every test."""
    with pool.connection() as connection:
        connection.execute("DROP SCHEMA IF EXISTS game CASCADE")
    progress = Progress(pool)
    progress.create_table()
    return progress


@pytest.fixture
def market(settings: dict[str, str]) -> Iterator[psycopg.Connection]:
    """Three open levels with made-up prices and AI results."""
    with psycopg.connect(
        host=settings["PGHOST"],
        user=settings["PGUSER"],
        dbname=settings["PGDATABASE"],
        autocommit=True,
    ) as connection:
        connection.execute("DROP SCHEMA IF EXISTS game CASCADE")
        connection.execute("DROP SCHEMA IF EXISTS market CASCADE")
        create_market(connection)
        add_prices(connection, "prices-1")
        add_ai_results(connection, "ai-1")
        yield connection


@pytest.fixture
def first_buy(request: pytest.FixtureRequest) -> int:
    """The real rule. A test about something else may wait with cash: `cash_is_fine`."""
    return 0 if request.node.get_closest_marker("cash_is_fine") else FIRST_BUY


@pytest.fixture
def games(pool: ConnectionPool, market: psycopg.Connection, first_buy: int) -> Games:
    """The real game, before anybody has played."""
    games = KnowsAll(pool, first_buy, in_order)
    games.create_tables()
    return games


@pytest.fixture
def site(games: Games, pool: ConnectionPool, first_buy: int) -> Games:
    """The game of the server. It answers the Joker by itself, a test of him has its own one."""
    return KnowsAll(pool, first_buy, in_order)


@pytest.fixture
def address(site: Games, pool: ConnectionPool) -> Iterator[str]:
    """The real server on a free port of this computer. The player is "me"."""
    with socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    app = create_app(Progress(pool), pool, site, local_player="me")
    web = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    thread = Thread(target=web.run)
    thread.start()
    while not web.started:
        sleep(0.02)
    yield f"http://127.0.0.1:{port}/"
    web.should_exit = True
    thread.join()


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    """The Chrome of this computer. The computers of GitHub have it too."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        yield browser
        browser.close()


@pytest.fixture
def open_game(browser: Browser, address: str) -> Iterator[Open]:
    """Opens the page in this size. At the end there must be no error in the browser."""
    pages, errors = [], []

    def open_page(size: tuple[int, int] = PHONE) -> Page:
        page = browser.new_page(viewport={"width": size[0], "height": size[1]})
        page.set_default_timeout(5_000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        # Our rules for the page refuse something, for example a style that is not from our file.
        page.on("console", lambda m: "Content Security" in m.text and errors.append(m.text))
        pages.append(page)
        page.goto(address)
        # A fresh Chrome on a slow computer needs time for its first page. That is not a slow tap.
        expect(page.get_by_text("Loading...")).to_have_count(0, timeout=30_000)
        return page

    yield open_page
    for page in pages:
        page.close()
    assert errors == []
