"""The web server: one page and two small requests."""

from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StrictInt

from stock_app.progress import LAST_DAY, Progress, WrongDay

STATIC = Path(__file__).parent / "static"


class Game(BaseModel):
    day: int
    last_day: int = LAST_DAY


class Click(BaseModel):
    day: StrictInt


def create_app() -> FastAPI:
    app = FastAPI(title="Stock game", docs_url=None, redoc_url=None, openapi_url=None)
    progress = Progress()

    @app.middleware("http")
    async def always_newest(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.exception_handler(WrongDay)
    def wrong_day(request: Request, error: WrongDay) -> JSONResponse:
        return JSONResponse(Game(day=progress.day).model_dump(), status_code=409)

    @app.get("/")
    def page() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/api/game")
    def game() -> Game:
        return Game(day=progress.day)

    @app.post("/api/next-day")
    def next_day(click: Click) -> Game:
        return Game(day=progress.next_day(click.day))

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
