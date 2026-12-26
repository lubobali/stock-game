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

MADE_UP = Path(__file__).parent.parent / ".local" / "made_up"


def fill(settings: dict[str, str]) -> None:
    with psycopg.connect(
        host=settings["PGHOST"],
        user=settings["PGUSER"],
        dbname=settings["PGDATABASE"],
        autocommit=True,
    ) as connection:
        create_market(connection)
        if connection.execute("SELECT version FROM market.live").fetchone() == (None,):
            add_prices(connection, "made-up")
            add_ai_results(connection, "made-up")


if __name__ == "__main__":
    data = Path(sys.argv[1]) if len(sys.argv) > 1 else MADE_UP
    data.parent.mkdir(exist_ok=True)
    with local_postgres(data) as settings:
        if data == MADE_UP:
            fill(settings)
        login = {name: os.environ[name] for name in ("AI_PROFILE",) if name in os.environ}
        start(settings | login, local_player="me")
