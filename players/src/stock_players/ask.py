"""Ask an AI one question. If we can't be sure what happened, we never ask by ourselves again."""

import json
import time
from collections.abc import Callable
from decimal import Decimal

import httpx

from stock_players import text
from stock_players.judge import Judged
from stock_players.players import Player
from stock_players.store import Store

URL = "https://openrouter.ai/api/v1/chat/completions"
WAITS = (2, 4, 8, 16)
LONGEST_WAIT = 120
TIMEOUT = httpx.Timeout(600, connect=30)


class KeyProblemError(Exception):
    """The key, its limit or the request is wrong. Trying again would not help."""


class ServiceDownError(Exception):
    """The service refused several times."""


class UnknownChargeError(Exception):
    """Maybe we paid, maybe not. A person must look at the bill and decide."""


def whole_request(player: Player, question: str) -> dict:
    """The text and the form are the same for all AIs."""
    return text.request(question) | {
        "model": player.model,
        "reasoning": {"effort": player.effort},
        "provider": {
            "only": [player.provider],
            "allow_fallbacks": False,
            "require_parameters": True,
            "data_collection": "deny",
            # Some makers sell the same model faster for twice the price.
            "max_price": {
                "prompt": float(player.price_in),
                "completion": float(player.price_out),
                "request": 0,
            },
        },
    }


def highest_cost(player: Player, request: dict) -> Decimal:
    """A token has at least one byte, and we count the whole request with the form."""
    size = len(json.dumps(request).encode())
    return (size * player.price_in + text.MAX_TOKENS * player.price_out) / 1_000_000


def ask(
    player: Player,
    request: dict,
    about: dict,
    client: httpx.Client,
    key: str,
    store: Store,
    wait: Callable[[float], object] = time.sleep,
) -> Judged:
    highest = highest_cost(player, request)
    judged = Judged("free", Decimal(0), {}, "")
    for pause in (*WAITS, None):
        number = store.asked(about, highest)
        start, asked_to_wait = time.monotonic(), 0.0
        try:
            response = client.post(
                URL, json=request, headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT
            )
            body = response.text
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            store.not_sent(number)
            judged = store.attempts[number].judged
        except httpx.HTTPError as error:
            raise UnknownChargeError(f"{_where(about)}: {type(error).__name__}") from None
        else:
            seconds = round(time.monotonic() - start, 1)
            judged = store.reply(number, response.status_code, body, seconds)
            asked_to_wait = _seconds(response.headers.get("retry-after"))
            if judged.kind == "unknown":
                raise UnknownChargeError(f"{_where(about)}: {judged.why}")
            if judged.kind == "complete":
                if judged.cost > highest:
                    raise UnknownChargeError(f"{_where(about)}: it cost more than possible")
                return judged
            if response.status_code not in (429, 503):
                raise KeyProblemError(f"{_where(about)}: refused with {judged.why}")
        if asked_to_wait > LONGEST_WAIT:
            break
        if pause is not None:
            wait(max(pause, asked_to_wait))
    raise ServiceDownError(f"{_where(about)}: no answer, {judged.why}")


def _where(about: dict) -> str:
    return f"{about['player']}, level {about['level']}, day {about['day']}"


def _seconds(header: str | None) -> float:
    return float(header) if header and header.isascii() and header.isdigit() else 0.0
