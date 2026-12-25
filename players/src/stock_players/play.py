"""One AI plays one level. The engine counts everything."""

import json
import time
from collections.abc import Callable
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

import httpx
from stock_engine.play import DayResult, Status, play_day
from stock_engine.portfolio import Portfolio

from stock_players import text
from stock_players.answer import read
from stock_players.ask import UnknownChargeError, ask, whole_request
from stock_players.levels import LAST_DAY, Level
from stock_players.players import PLAYERS, Player
from stock_players.simple import SEED
from stock_players.store import Store, WrongAnswersError

# The first run is in "ai". It had only the prices of 30 days and never changes again.
RUN = "ai_extended"
SCORING = 1  # Goes up if we ever count an answer in another way.


def answers_beside(key: Path) -> Path:
    return key.resolve().parent / RUN / "answers.jsonl"


def made_with(data: str) -> dict:
    """Everything that must be the same for all answers in one file."""
    return {
        "text": text.version(),
        "scoring": SCORING,
        "engine": version("stock-engine"),
        "data": data,
        "random player": SEED,
        "models": {
            player.name: [player.model, player.provider, player.effort] for player in PLAYERS
        },
    }


def play_level(
    level: Level,
    player: Player,
    client: httpx.Client,
    key: str,
    store: Store,
    wait: Callable[[float], object] = time.sleep,
    last: int = LAST_DAY - 1,
) -> list[DayResult]:
    """Days that are saved are played again from the file. Only missing days are asked."""
    game, portfolio, results = level.game(), level.start(), []
    for day in range(1, last + 1):
        request = whole_request(player, text.question(level, day, portfolio))
        about = {
            "player": player.name,
            "level": level.number,
            "day": day,
            "round_id": game.round_id,
            "request": sha256(json.dumps(request, sort_keys=True).encode()).hexdigest(),
        }
        where = (player.name, level.number, day)
        if any(attempt.about != about for attempt in store.tried(where)):
            raise WrongAnswersError(f"{where}: there was another question for this day")
        saved = store.answer(where)
        if saved:
            judged = saved.judged
        elif where in store.unknown():
            raise UnknownChargeError(f"{where}: we don't know if this question was paid")
        else:
            judged = ask(player, request, about, client, key, store, wait)
        if not player.is_from(judged.body):
            raise WrongAnswersError(f"{where}: the answer is from another model or provider")
        results.append(_play(level, portfolio, day, judged.body))
        portfolio = results[-1].portfolio
    if last == LAST_DAY - 1:
        results.append(play_day(game, portfolio, day=LAST_DAY, orders=[]))
    return results


def _play(level: Level, portfolio: Portfolio, day: int, body: dict) -> DayResult:
    answer = read(body)
    result = play_day(level.game(), portfolio, day=day, orders=answer.orders)
    if answer.unusable is None:
        return result
    return DayResult(result.portfolio, result.total, Status.BROKEN, answer.unusable)
