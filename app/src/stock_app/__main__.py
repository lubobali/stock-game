"""Start the page. Databricks runs this. On our own computer use tools/run_local.py."""

import os
from collections.abc import Mapping
from pathlib import Path
from threading import Thread

import uvicorn
from databricks.sdk.config import Config

from stock_app.ai import Ai, Databricks, NoAi, does_it_answer, sender
from stock_app.database import open_pool
from stock_app.game import Games
from stock_app.progress import Progress
from stock_app.web import PAGE, create_app


def address(settings: Mapping[str, str]) -> tuple[str, int]:
    """Databricks says which port to use. On our own computer nobody else can open the page."""
    port = settings.get("DATABRICKS_APP_PORT")
    return ("127.0.0.1", 8123) if port is None else ("0.0.0.0", int(port))


def ai_for(settings: Mapping[str, str]) -> Ai:
    """On Databricks the app asks with its own login. AI_PROFILE is a login on our own computer."""
    if "LAKEBASE_ENDPOINT" in settings:
        return Databricks(sender(Config()))
    if profile := settings.get("AI_PROFILE"):
        return Databricks(sender(Config(profile=profile)))
    return NoAi()


def start(settings: Mapping[str, str], local_player: str | None = None, page: Path = PAGE) -> None:
    host, port = address(settings)
    with open_pool(settings) as pool:
        progress = Progress(pool)
        progress.create_table()
        games = Games(pool)
        games.create_tables()
        ai = ai_for(settings)
        # In its own thread: the game starts at once, with or without the AI.
        Thread(target=lambda: print(does_it_answer(ai), flush=True), daemon=True).start()
        app = create_app(progress, pool, games, local_player, ai, page)
        uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    start(os.environ)
