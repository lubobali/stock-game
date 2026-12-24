"""What a reply of the service means, and what it cost. Only the raw reply decides this.

complete   The AI finished. The answer counts, good or bad, and is never asked again.
free       The service refused before any AI worked. We can ask again.
unknown    We can't know if an AI worked and if we paid. Everything stops, and a person decides.
"""

import json
from decimal import Decimal
from typing import NamedTuple

FREE = (400, 401, 402, 403, 404, 429, 503)
FINISHED = ("stop", "length", "content_filter")


class Judged(NamedTuple):
    kind: str
    cost: Decimal
    body: dict
    why: str = ""


def judge(status: int, text: str, highest: Decimal) -> Judged:
    if status in FREE:
        return Judged("free", Decimal(0), {}, f"status {status}")
    if status != 200:
        return Judged("unknown", highest, {}, f"status {status}")
    try:
        body = json.loads(text, parse_float=Decimal)
    except (ValueError, RecursionError):
        return Judged("unknown", highest, {}, "a reply that is no JSON")
    problem = _why_not_complete(body)
    if problem:
        return Judged("unknown", highest, {}, problem)
    return Judged("complete", _cost(body.get("usage"), highest), body)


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
    if not isinstance(message, dict) or not isinstance(message.get("content"), str | None):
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
        other = _money(details.get("upstream_inference_cost") if isinstance(details, dict) else 0)
        return highest if other is None else cost + other
    return cost


def _money(value: object) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        return None
    amount = Decimal(value)
    return amount if amount.is_finite() and amount >= 0 else None
