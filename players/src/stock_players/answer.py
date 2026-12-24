"""Turn the finished answer of an AI into orders. The engine checks every order after this."""

import json
from dataclasses import dataclass, field

from stock_engine.play import Order

SCHEMA = {
    "type": "object",
    "properties": {
        "orders": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "stock": {"type": "string", "enum": ["A", "B", "C", "D", "E"]},
                    "side": {"type": "string", "enum": ["buy", "sell"]},
                    "shares": {"type": "integer"},
                },
                "required": ["stock", "side", "shares"],
                "additionalProperties": False,
            },
        },
        "why": {"type": "string"},
    },
    "required": ["orders", "why"],
    "additionalProperties": False,
}

# All of them count as a wait, for every AI. Orders against the rules are counted by the engine.
TOO_LONG = "the answer was too long"
REFUSED = "the AI or its filter refused to answer"
WRONG_FORM = "the answer had the wrong form"
UNUSABLE = (TOO_LONG, REFUSED, WRONG_FORM)


@dataclass(frozen=True)
class Answer:
    orders: list[Order] = field(default_factory=list)
    why: str = ""
    unusable: str | None = None


def read(body: dict) -> Answer:
    """`body` is a complete reply, already checked by `judge`."""
    if body.get("refused"):
        return Answer(unusable=REFUSED)
    choice = body["choices"][0]
    message = choice["message"]
    if choice["finish_reason"] == "length":
        return Answer(unusable=TOO_LONG)
    if choice["finish_reason"] == "content_filter" or message.get("refusal"):
        return Answer(unusable=REFUSED)
    try:
        found = json.loads(message["content"] or "", object_pairs_hook=_no_double_names)
        return Answer(_orders(found), found["why"])
    except (ValueError, RecursionError):
        return Answer(unusable=WRONG_FORM)


def _no_double_names(pairs: list[tuple[str, object]]) -> dict:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("a name is there twice")
    return dict(pairs)


def _orders(found: object) -> list[Order]:
    if not isinstance(found, dict) or found.keys() != {"orders", "why"}:
        raise ValueError("wrong names")
    if not isinstance(found["why"], str) or not isinstance(found["orders"], list):
        raise ValueError("wrong types")
    for row in found["orders"]:
        if not isinstance(row, dict) or row.keys() != {"stock", "side", "shares"}:
            raise ValueError("wrong names in an order")
        if [type(row[name]) for name in ("stock", "side", "shares")] != [str, str, int]:
            raise ValueError("wrong types in an order")
    return [Order(row["stock"], row["side"], row["shares"]) for row in found["orders"]]
