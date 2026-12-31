"""Try the game on this computer, with its own small database.

python tools/run_local.py                 Made-up prices
python tools/run_local.py DATA_FOLDER     Real prices, from pipeline/tools/load_local.py

AI_PROFILE=... before it uses the AI with this login of the Databricks command line.
"""

import os
import sys
from pathlib import Path

import psycopg
from local_postgres import local_postgres
from made_up_market import add_ai_results, add_prices, create_market

from stock_app.__main__ import start
from stock_app.web import PAGE

MADE_UP = Path(__file__).parent.parent / ".local" / "made_up"
SETS = 7  # The longest game: five levels, and two of them twice.
VERSION = f"made-up-{SETS}"
LABEL = "Practice copy: all prices and all bot scores here are made up."


def fill(settings: dict[str, str]) -> None:
    with psycopg.connect(
        host=settings["PGHOST"],
        user=settings["PGUSER"],
        dbname=settings["PGDATABASE"],
        autocommit=True,
    ) as connection:
        create_market(connection)
        if connection.execute("SELECT version FROM market.live").fetchone() != (VERSION,):
            add_prices(connection, VERSION, SETS)
            add_ai_results(connection, VERSION, SETS)


def practice_page(folder: Path) -> Path:
    """The page of the game with our label under the sign. The online game never has it."""
    top, below = PAGE.read_text().split("</header>")
    page = folder / "practice.html"
    page.write_text(f'{top}</header>\n    <p class="message">{LABEL}</p>{below}')
    return page


if __name__ == "__main__":
    data = Path(sys.argv[1]) if len(sys.argv) > 1 else MADE_UP
    data.parent.mkdir(exist_ok=True)
    with local_postgres(data) as settings:
        page = PAGE
        if data == MADE_UP:
            fill(settings)
            page = practice_page(data.parent)
        login = {name: os.environ[name] for name in ("AI_PROFILE",) if name in os.environ}
        start(settings | login, local_player="me", page=page)
