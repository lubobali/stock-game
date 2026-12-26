"""Start the page. Databricks runs this. On our own computer use tools/run_local.py."""

import os
from collections.abc import Mapping

import uvicorn

from stock_app.database import open_pool
from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.web import create_app


def address(settings: Mapping[str, str]) -> tuple[str, int]:
    """Databricks says which port to use. On our own computer nobody else can open the page."""
    port = settings.get("DATABRICKS_APP_PORT")
    return ("127.0.0.1", 8123) if port is None else ("0.0.0.0", int(port))


def start(settings: Mapping[str, str], local_player: str | None = None) -> None:
    host, port = address(settings)
    with open_pool(settings) as pool:
        progress = Progress(pool)
        progress.create_table()
        games = Games(pool)
        games.create_tables()
        uvicorn.run(create_app(progress, pool, games, local_player), host=host, port=port)


if __name__ == "__main__":
    start(os.environ)
