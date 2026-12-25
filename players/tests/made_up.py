"""A made-up level, and a made-up AI service that costs nothing."""

import json
import random
from collections.abc import Callable
from dataclasses import replace
from datetime import date, timedelta

import httpx

from stock_players.levels import FIRST_DAY, LAST_DAY, SLOTS, Clue, History, Level

OLDER = 400  # Days before the 30 days that are shown one by one


def made_up_level(number: int = 1, last_day: date = date(2020, 1, 15)) -> Level:
    dice = random.Random(number)
    cents, clues = {}, {}
    for slot in SLOTS:
        price = dice.randrange(2_000, 30_000)
        for day in range(FIRST_DAY, LAST_DAY + 1):
            price = max(100, price + dice.randrange(-price // 25, price // 25 + 1))
            cents[day, slot] = price
            if day >= 1:
                clues[day, slot] = Clue(
                    trend=dice.randrange(-900, 900),
                    low=price // 2,
                    high=price * 2,
                    activity=dice.randrange(20, 400),
                    risk=dice.randrange(50, 400),
                    risk_word=dice.choice(["low", "medium", "high"]),
                )
    days, day = [], last_day
    while len(days) < OLDER + LAST_DAY + 1 - FIRST_DAY:
        if day.weekday() < 5:
            days.append(day)
        day -= timedelta(1)
    older = [tuple(dice.randrange(2_000, 30_000) for _ in SLOTS) for _ in range(OLDER)]
    shown = [tuple(cents[d, slot] for slot in SLOTS) for d in range(FIRST_DAY, LAST_DAY + 1)]
    return Level(number, cents, clues, History(tuple(reversed(days)), (*older, *shown)))


def with_other_future(level: Level, day: int) -> Level:
    """Every number after `day` is different."""
    end = len(level.history.days) - LAST_DAY + day
    rows = level.history.rows
    return replace(
        level,
        cents={key: c + 1_111 if key[0] > day else c for key, c in level.cents.items()},
        clues={
            key: Clue(1, 2, 3, 4, 5, "high") if key[0] > day else clue
            for key, clue in level.clues.items()
        },
        history=level.history._replace(
            rows=(*rows[:end], *(tuple(c + 1_111 for c in row) for row in rows[end:]))
        ),
    )


def reply(content: str | None, cost: float = 0.01, finish: str = "stop") -> dict:
    return {
        "id": "gen-1",
        "model": "maker/model-1",
        "provider": "Maker",
        "choices": [{"finish_reason": finish, "message": {"content": content}}],
        "usage": {"prompt_tokens": 3_000, "completion_tokens": 900, "cost": cost},
    }


def moves(*orders: tuple[str, str, int]) -> str:
    rows = [{"stock": stock, "side": side, "shares": shares} for stock, side, shares in orders]
    return json.dumps({"orders": rows, "why": "Made up."})


class Service:
    """Answers with `answer(request number)`: a reply, a status code or an error."""

    def __init__(self, answer: Callable[[int], object] = lambda _: reply(moves())) -> None:
        self.answer = answer
        self.requests: list[dict] = []
        self.headers: list[httpx.Headers] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        self.headers.append(request.headers)
        answer = self.answer(len(self.requests))
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, httpx.Response):
            return answer
        if isinstance(answer, int):
            return httpx.Response(answer, json={"error": {"message": "secret text"}})
        return httpx.Response(200, json=answer)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self))
