"""Turn the answer of an AI into orders. We trust nothing in it: the engine checks every order."""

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


@dataclass(frozen=True)
class Answer:
    orders: list[Order] = field(default_factory=list)
    why: str = ""
    broken: str | None = None
    """Why the answer can't be used. Then the player waits."""


def read(body: dict) -> Answer:
    choice = (body.get("choices") or [{}])[0]
    finish = choice.get("finish_reason")
    if finish == "length":
        return Answer(broken="the answer was too long")
    if finish == "content_filter":
        return Answer(broken="the AI refused to answer")
    content = (choice.get("message") or {}).get("content")
    if not content:
        return Answer(broken="the answer was empty")
    try:
        found = json.loads(content)
    except ValueError:
        return Answer(broken="the answer was no JSON")
    try:
        orders = [Order(row["stock"], row["side"], row["shares"]) for row in found["orders"]]
    except (KeyError, TypeError):
        return Answer(broken="the answer had the wrong form")
    return Answer(orders, str(found.get("why", "")))
