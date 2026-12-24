"""One AI plays one level. The engine counts everything."""

import time
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256

import httpx
from stock_engine.play import DayResult, Status, play_day

from stock_players import text
from stock_players.answer import read
from stock_players.ask import Money, ask
from stock_players.levels import LAST_DAY, Level
from stock_players.players import Player
from stock_players.store import Store, WrongAnswersError

__all__ = ["WrongAnswersError", "play_level"]


def play_level(
    level: Level,
    player: Player,
    client: httpx.Client,
    key: str,
    store: Store,
    money: Money,
    wait: Callable[[float], object] = time.sleep,
) -> list[DayResult]:
    """Days that are saved are played again from the file. Only missing days are asked."""
    game, portfolio, version = level.game(), level.start(), text.version()
    results = []
    for day in range(1, LAST_DAY):
        question = text.question(level, day, portfolio)
        about = {
            "player": player.name,
            "model": player.model,
            "text": version,
            "level": level.number,
            "day": day,
            "round_id": game.round_id,
            "question": sha256(question.encode()).hexdigest(),
        }
        saved = store.answers.get((player.name, level.number, day))
        if saved:
            _check_same(about, saved)
            body = saved["body"]
        else:
            body = ask(player, question, client, key, money, _saver(store, about), wait)
        result = _play(level, portfolio, day, body)
        results.append(result)
        portfolio = result.portfolio
    results.append(play_day(game, portfolio, day=LAST_DAY, orders=[]))
    return results


def _saver(store: Store, about: dict) -> Callable[[dict | None, float], None]:
    start = time.monotonic()

    def save(body: dict | None, cost: float) -> None:
        now = datetime.now(UTC).isoformat(timespec="seconds")
        seconds = round(time.monotonic() - start, 1)
        store.add({**about, "saved_at": now, "seconds": seconds, "cost": cost, "body": body})

    return save


def _check_same(about: dict, saved: dict) -> None:
    where = f"{about['player']}, level {about['level']}, day {about['day']}"
    if saved["text"] != about["text"] or saved["model"] != about["model"]:
        raise WrongAnswersError(f"{where}: this answer is for another text or model")
    if any(saved[name] != value for name, value in about.items()):
        raise WrongAnswersError(f"{where}: this answer is for another question")


def _play(level: Level, portfolio: object, day: int, body: dict) -> DayResult:
    answer = read(body)
    result = play_day(level.game(), portfolio, day=day, orders=answer.orders)
    if answer.broken is None:
        return result
    return DayResult(result.portfolio, result.total, Status.BROKEN, answer.broken)
