"""The web server: one page and two small requests."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from random import randrange
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, StrictInt

from stock_app.api import game_requests
from stock_app.progress import LAST_DAY, Progress
from stock_app.rules import FIRST_BUY

STATIC = Path(__file__).parent / "static"
# The page loads nothing from other websites, and no other website can show it in a frame.
ONLY_OURS = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"


class Game(BaseModel):
    day: int
    last_day: int = LAST_DAY


class Click(BaseModel):
    day: StrictInt


def create_app(
    progress: Progress,
    pool: ConnectionPool,
    local_player: str | None = None,
    first_buy: int = FIRST_BUY,
    pick: Callable[[int], int] = randrange,
) -> FastAPI:
    """`local_player` is only for our own computer, where nobody logs in.

    `pick` is the chance, see `Games`.
    """
    app = FastAPI(title="Beat the Bots", docs_url=None, redoc_url=None, openapi_url=None)

    def who_plays(x_forwarded_user: Annotated[str | None, Header()] = None) -> str:
        """Databricks checks the login and tells us who it is."""
        player = local_player or x_forwarded_user
        if not player:
            raise HTTPException(401, "Please log in.")
        return player

    Player = Annotated[str, Depends(who_plays)]

    @app.middleware("http")
    async def safe_and_newest(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        private = request.url.path.startswith("/api/")
        response.headers["Cache-Control"] = "no-store" if private else "no-cache"
        response.headers["Content-Security-Policy"] = ONLY_OURS
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/")
    def page() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/api/game")
    def game(player: Player) -> Game:
        return Game(day=progress.day(player))

    @app.post("/api/next-day")
    def next_day(click: Click, player: Player, response: Response) -> Game:
        if not progress.finish_day(player, click.day):
            response.status_code = 409  # Not the current day. The answer brings the real one.
        return Game(day=progress.day(player))

    app.include_router(game_requests(pool, who_plays, first_buy, pick))
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
