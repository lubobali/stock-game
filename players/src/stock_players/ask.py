"""Ask an AI once, and count the money."""

import time
from collections.abc import Callable
from threading import Lock

import httpx

from stock_players import text
from stock_players.players import Player

URL = "https://openrouter.ai/api/v1/chat/completions"
WAITS = (2, 4, 8, 16)
TIMEOUT = httpx.Timeout(600, connect=30)


class KeyProblemError(Exception):
    """The key, its limit or the request is wrong. Trying again would not help."""


class ServiceDownError(Exception):
    """The service failed several times."""


class MoneyLimitError(Exception):
    """The next answer could pass our limit."""


class Money:
    """Before every question we set aside the most it can cost."""

    def __init__(self, limit: float, spent: float = 0) -> None:
        self.limit, self.spent, self.set_aside = limit, spent, 0.0
        self.lock = Lock()

    def reserve(self, amount: float) -> None:
        with self.lock:
            if self.spent + self.set_aside + amount > self.limit:
                raise MoneyLimitError(f"${self.spent:.2f} of ${self.limit:.2f} are used")
            self.set_aside += amount

    def pay(self, reserved: float, cost: float) -> None:
        with self.lock:
            self.set_aside -= reserved
            self.spent += cost


def highest_cost(player: Player, request: dict) -> float:
    """A token has at least one letter, so this is always more than the real cost."""
    letters = sum(len(message["content"]) for message in request["messages"])
    return (letters * player.price_in + text.MAX_TOKENS * player.price_out) / 1e6


def ask(
    player: Player,
    question: str,
    client: httpx.Client,
    key: str,
    money: Money,
    save: Callable[[dict | None, float], None],
    wait: Callable[[float], object] = time.sleep,
) -> dict:
    """`save` gets every answer, and its cost, before anybody else sees it."""
    request = text.request(question)
    highest = highest_cost(player, request)
    whole = request | {
        "model": player.model,
        "provider": {
            "only": [player.provider],
            "allow_fallbacks": False,
            "require_parameters": True,
            "data_collection": "deny",
            # Some makers sell the same model faster for twice the price.
            "max_price": {"prompt": player.price_in, "completion": player.price_out},
        },
    }
    problem = ""
    for pause in (*WAITS, None):
        money.reserve(highest)
        cost = 0.0
        try:
            response = client.post(
                URL, json=whole, headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT
            )
            status = response.status_code
            if status == 200:
                body = response.json()
                if _is_answer(body):
                    cost = _cost(body, highest)
                    save(body, cost)
                    return body
                problem = "an error instead of an answer"
                if isinstance(body, dict) and body.get("usage"):
                    cost = _cost(body, highest)
                    save(None, cost)
            elif status in (408, 429) or status >= 500:
                problem = f"status {status}"
            else:
                raise KeyProblemError(f"{player.name}: the service refused with status {status}")
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            problem = type(error).__name__  # The question never arrived.
        except (httpx.TransportError, ValueError) as error:
            problem = type(error).__name__
            cost = highest  # The AI may have worked for it.
            save(None, cost)
        finally:
            money.pay(highest, cost)
        if pause is not None:
            wait(pause)
    raise ServiceDownError(f"{player.name}: no answer after {len(WAITS) + 1} tries, {problem}")


def _is_answer(body: object) -> bool:
    """The service can also fail in the middle of an answer. That is not the fault of the AI."""
    if not isinstance(body, dict) or "error" in body:
        return False
    choice = (body.get("choices") or [{}])[0]
    return choice.get("finish_reason") != "error" and "error" not in choice


def _cost(body: dict, highest: float) -> float:
    cost = (body.get("usage") or {}).get("cost")
    return float(cost) if isinstance(cost, int | float) and cost >= 0 else highest
