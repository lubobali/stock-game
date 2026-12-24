"""What a reply of the service means, and what it cost. Only the raw reply decides this.

complete   The AI finished. The answer counts, good or bad, and is never asked again.
free       The service refused before any AI worked. We can ask again.
unknown    We can't know if an AI worked and if we paid. Everything stops, and a person decides.
"""

import json
from decimal import Decimal
from typing import NamedTuple

FREE = (400, 401, 402, 404, 429, 503)
# The service reports these two as an error, but the AI or its filter did refuse.
REFUSALS = ("refusal", "content_policy_violation")
FINISHED = ("stop", "length", "content_filter")


class Judged(NamedTuple):
    kind: str
    cost: Decimal
    body: dict
    why: str = ""


def judge(status: int, text: str, highest: Decimal) -> Judged:
    try:
        body = json.loads(text, parse_float=Decimal)
    except (ValueError, ArithmeticError, RecursionError):
        body = None
    if status == 403 and _details(body).get("error_type") in REFUSALS:
        refused = {"refused": True, "provider": _details(body).get("provider_name")}
        return Judged("complete", _cost(body.get("usage"), highest), refused)
    if status in FREE and _is_clear_error(body):
        return Judged("free", Decimal(0), {}, f"status {status}")
    if status != 200:
        return Judged("unknown", highest, {}, f"status {status}")
    problem = _why_not_complete(body)
    if problem:
        return Judged("unknown", highest, {}, problem)
    return Judged("complete", _cost(body.get("usage"), highest), body)


def _details(body: object) -> dict:
    error = body.get("error") if isinstance(body, dict) else None
    details = error.get("metadata") if isinstance(error, dict) else None
    return details if isinstance(details, dict) else {}


def _is_clear_error(body: object) -> bool:
    """We can read it, it is an error, and nothing in it says that an AI worked."""
    if not isinstance(body, dict) or not isinstance(body.get("error"), dict):
        return False
    return not any(body.get(name) for name in ("id", "usage", "choices"))


def _why_not_complete(body: object) -> str | None:
    if not isinstance(body, dict):
        return "a reply in the wrong form"
    if body.get("error") is not None:
        return "an error instead of an answer"
    choices = body.get("choices")
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        return "a reply without an answer"
    choice = choices[0]
    if choice.get("error") is not None or choice.get("finish_reason") not in FINISHED:
        return "an answer that broke in the middle"
    message = choice.get("message")
    if not isinstance(message, dict):
        return "an answer in the wrong form"
    if choice["finish_reason"] == "content_filter" or message.get("refusal"):
        return None
    if "content" not in message or not isinstance(message["content"], str | None):
        return "an answer in the wrong form"
    usage = body.get("usage")
    if isinstance(usage, dict) and usage.get("completion_tokens") == 0:
        return "a reply without any work of the AI"
    return None


def _cost(usage: object, highest: Decimal) -> Decimal:
    """Without a clear price we count the highest one."""
    if not isinstance(usage, dict):
        return highest
    cost = _money(usage.get("cost"))
    if cost is None:
        return highest
    if usage.get("is_byok"):  # Then a part of the bill comes from the maker of the AI.
        details = usage.get("cost_details")
        other = (
            _money(details.get("upstream_inference_cost")) if isinstance(details, dict) else None
        )
        return highest if other is None else cost + other
    return cost


def _money(value: object) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        return None
    amount = Decimal(value)
    return amount if amount.is_finite() and 0 <= amount < 1_000_000 else None
