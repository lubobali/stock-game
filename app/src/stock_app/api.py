"""The requests of the game. The player comes only from the login, never from the browser."""

from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, ConfigDict, Field
from stock_engine.play import Order

from stock_app.game import Games, MovedError, Position, RefusedError
from stock_app.views import State, show_state


class Asked(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Start(Asked):
    level: int


class Skip(Asked):
    level: int
    day: int


class AskedOrder(Asked):
    slot: Literal["A", "B", "C", "D", "E"]
    side: Literal["buy", "sell"]
    shares: int = Field(ge=1, le=1_000_000_000)


class Play(Skip):
    orders: list[AskedOrder] = Field(max_length=5)


def only_our_page(sec_fetch_site: Annotated[str | None, Header()] = None) -> None:
    """Every browser says where a click comes from. Another website may not click for a player."""
    if sec_fetch_site not in (None, "same-origin"):
        raise HTTPException(403, "Please use the page of the game.")


def game_requests(pool: ConnectionPool, who_plays: Callable[..., str]) -> APIRouter:
    router = APIRouter(prefix="/api")
    games = Games(pool)
    Player = Annotated[str, Depends(who_plays)]
    ours = [Depends(only_our_page)]

    def show(now: Position | None) -> State:
        with pool.connection() as connection:
            return show_state(connection, now)

    def after(
        player: str, response: Response, click: Callable[[], Position]
    ) -> State | JSONResponse:
        """The state after a click. An old click changes nothing and gets the real state."""
        try:
            return show(click())
        except MovedError:
            response.status_code = 409
            return show(games.position(player))
        except RefusedError as problem:
            return JSONResponse({"message": str(problem)}, 422)

    @router.get("/state")
    def state(player: Player) -> State:
        return show(games.position(player))

    @router.post("/start", response_model=State, dependencies=ours)
    def start(asked: Start, player: Player, response: Response) -> State | JSONResponse:
        return after(player, response, lambda: games.start(player, asked.level))

    @router.post("/play", response_model=State, dependencies=ours)
    def play(asked: Play, player: Player, response: Response) -> State | JSONResponse:
        orders = [Order(order.slot, order.side, order.shares) for order in asked.orders]
        return after(player, response, lambda: games.play(player, asked.level, asked.day, orders))

    @router.post("/skip", response_model=State, dependencies=ours)
    def skip(asked: Skip, player: Player, response: Response) -> State | JSONResponse:
        return after(player, response, lambda: games.skip(player, asked.level, asked.day))

    return router
