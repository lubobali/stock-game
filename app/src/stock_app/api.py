"""The requests of the game. The player comes only from the login, never from the browser."""

from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, ConfigDict, Field
from stock_engine.play import Order

from stock_app.ai import Ai
from stock_app.behind import Behind, show_behind
from stock_app.example import Example, show_example
from stock_app.explain import Explained, explain_example
from stock_app.game import Games, MovedError
from stock_app.history import History, show_history
from stock_app.position import Position, RefusedError
from stock_app.results import Result, show_result
from stock_app.saves import all_ended, ended_levels
from stock_app.scores import Scores, show_scores
from stock_app.state import State, show_state
from stock_app.talk import Coached, explain_loss
from stock_app.why_lost import explain_answer

# False: the player always reads our own sentences, from the same facts of the whole level.
# On since run 3, where none of the shown texts of the AI was untrue (evals/README.md).
COACH_AI = True

Slot = Literal["A", "B", "C", "D", "E"]


class Asked(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Start(Asked):
    """`step` is the number of the try in this game. Every click names it, and most name the day."""

    game: int = 1
    step: int


class Skip(Start):
    day: int


class AskedOrder(Asked):
    slot: Slot
    side: Literal["buy", "sell"]
    shares: int = Field(ge=1, le=1_000_000_000)


class Answer(Skip):
    slot: Slot


class Play(Skip):
    orders: list[AskedOrder] = Field(max_length=5)


def only_our_page(sec_fetch_site: Annotated[str | None, Header()] = None) -> None:
    """Every browser says where a click comes from. Another website may not click for a player."""
    if sec_fetch_site not in (None, "same-origin"):
        raise HTTPException(403, "Please use the page of the game.")


def game_requests(
    pool: ConnectionPool, who_plays: Callable[..., str], games: Games, ai: Ai
) -> APIRouter:
    router = APIRouter(prefix="/api")
    Player = Annotated[str, Depends(who_plays)]
    ours = [Depends(only_our_page)]

    def show(player: str, now: Position | None) -> State:
        with pool.connection() as connection:
            last = 0 if now is None else now.step if now.finished else now.step - 1
            ended = ended_levels(connection, player, now.game, last) if now and last else []
            return show_state(connection, now, ended)

    def after(
        player: str, response: Response, click: Callable[[], Position]
    ) -> State | JSONResponse:
        """The state after a click. An old click changes nothing and gets the real state."""
        try:
            return show(player, click())
        except MovedError:
            response.status_code = 409
            return show(player, games.position(player))
        except RefusedError as problem:
            return JSONResponse({"message": str(problem)}, 422)

    @router.get("/state")
    def state(player: Player) -> State:
        return show(player, games.position(player))

    @router.get("/history")
    def history(player: Player, step: int, day: int, slot: Slot, game: int = 1) -> History:
        """All prices of one stock up to today, if the player is really on this day."""
        now = games.position(player)
        if not (now and now.playing and (now.game, now.step, now.day) == (game, step, day)):
            raise HTTPException(409, "The game is on another day.")
        if now.question:
            raise HTTPException(409, "First answer the Joker.")
        with pool.connection() as connection:
            return show_history(connection, now, slot)

    @router.get("/example")
    def example(player: Player, step: int, day: int, game: int = 1) -> Example | None:
        """A similar moment from the past, after the right answer of this day."""
        now = games.position(player)
        if not (now and (now.game, now.step) == (game, step)):
            raise HTTPException(409, "The game is on another day.")
        try:
            with pool.connection() as connection:
                return show_example(connection, now, day)
        except LookupError:
            raise HTTPException(404, "There is no example for this day.") from None

    @router.post("/explain", dependencies=ours)
    def explain(asked: Skip, player: Player) -> Explained:
        """The AI explains the example of this day in two sentences, or nobody does."""
        now = games.position(player)
        if not (now and (now.game, now.step) == (asked.game, asked.step)):
            raise HTTPException(409, "The game is on another day.")
        try:
            return explain_example(pool, ai, player, now, asked.day)
        except LookupError:
            raise HTTPException(404, "There is no example for this day.") from None

    @router.get("/result")
    def result(player: Player, step: int, game: int = 1) -> Result:
        """Only of a level that this player has finished."""
        for done in games.levels(player, game):
            if done.step == step and done.finished:
                with pool.connection() as connection:
                    ended = ended_levels(connection, player, game, step)
                    return show_result(connection, done, ended)
        raise HTTPException(404, "This level is not finished.")

    @router.post("/coach", dependencies=ours, response_model_exclude_none=True)
    def why_did_i_lose(asked: Start, player: Player) -> Coached:
        """Only for an own try that is over and cost a life."""
        for done in games.levels(player, asked.game):
            if done.step == asked.step and done.finished and not done.old:
                with pool.connection() as connection:
                    ended = ended_levels(connection, player, asked.game, asked.step)
                if ended[-1].passed is False:
                    coach, why = ai if COACH_AI else None, ended[-1].why
                    if why == "question":
                        return explain_answer(pool, coach, player, done)
                    return explain_loss(pool, coach, player, done, why)
        raise HTTPException(404, "No life was lost here.")

    @router.post("/why", dependencies=ours, response_model_exclude_none=True)
    def why_was_it_wrong(asked: Skip, player: Player) -> Coached:
        """Only for a wrong answer of today, while the level goes on."""
        now = games.position(player)
        if not (now and (now.game, now.step, now.day) == (asked.game, asked.step, asked.day)):
            raise HTTPException(409, "The game is on another day.")
        try:
            return explain_answer(pool, ai if COACH_AI else None, player, now)
        except LookupError:
            raise HTTPException(404, "There is no wrong answer today.") from None

    @router.get("/behind")
    def behind(player: Player) -> Behind:
        """The data pipeline behind the game, with real numbers."""
        with pool.connection() as connection:
            return show_behind(connection)

    @router.get("/scores")
    def scores(player: Player, game: int | None = None) -> Scores:
        """Of one game. Without a number it is the newest one."""
        now = games.position(player)
        newest = now.game if now else 1
        game = game or newest
        levels = games.levels(player, game)
        with pool.connection() as connection:
            return show_scores(connection, game, newest, levels, all_ended(connection, player))

    @router.post("/start", response_model=State, dependencies=ours)
    def start(asked: Start, player: Player, response: Response) -> State | JSONResponse:
        return after(player, response, lambda: games.start(player, asked.step, asked.game))

    @router.post("/play", response_model=State, dependencies=ours)
    def play(asked: Play, player: Player, response: Response) -> State | JSONResponse:
        orders = [Order(order.slot, order.side, order.shares) for order in asked.orders]
        return after(
            player,
            response,
            lambda: games.play(player, asked.step, asked.day, orders, asked.game),
        )

    @router.post("/answer", response_model=State, dependencies=ours)
    def answer(asked: Answer, player: Player, response: Response) -> State | JSONResponse:
        """To the question of the Joker."""
        return after(
            player,
            response,
            lambda: games.answer(player, asked.step, asked.day, asked.slot, asked.game),
        )

    @router.post("/skip", response_model=State, dependencies=ours)
    def skip(asked: Skip, player: Player, response: Response) -> State | JSONResponse:
        return after(
            player, response, lambda: games.skip(player, asked.step, asked.day, asked.game)
        )

    return router
