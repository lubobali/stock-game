"""The two tools of the coach. They only read, and only the lost try of this player.

The AI says which stock and which day it wants to see. Everything else comes from our server.
A wrong wish gets an error in simple words back, so the AI can correct it.
"""

import json
from typing import Any

from psycopg_pool import ConnectionPool
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from stock_app.checked import Fact
from stock_app.coach import Story, example_lines
from stock_app.example import Moment, find
from stock_app.facts import read_facts
from stock_app.lesson import Asks, Lesson
from stock_app.position import Position
from stock_app.stocks import STOCKS, traded_on
from stock_app.words import dollars

LOOK, SEARCH = "look_at_trades", "find_similar_example"


class Nothing(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Wish(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    stock: str
    day: int = Field(ge=1)


def _tool(name: str, about: str, fields: dict[str, Any]) -> dict[str, Any]:
    form = {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }
    return {
        "type": "function",
        "function": {"name": name, "description": about, "parameters": form},
    }


TOOLS = [
    _tool(LOOK, "The lost try of the player: the mistake, and what every stock made or cost.", {}),
    _tool(
        SEARCH,
        "A similar moment of another stock from the past, and what happened in the 10 days after.",
        {
            "stock": {"type": "string", "description": "The name of a stock of the player"},
            "day": {"type": "integer", "description": "The day of the try that it is about"},
        },
    ),
]


class Tools:
    """`steps` are the tools that gave an answer, in order."""

    def __init__(self, pool: ConnectionPool, now: Position, lesson: Lesson) -> None:
        self._pool, self._now, self._lesson = pool, now, lesson
        with pool.connection() as connection:
            rows = connection.execute(STOCKS, [now.versions.prices, now.level]).fetchall()
        self._slots = {name: slot for slot, _, name, *_ in rows}
        self._asked: set[tuple[str, str]] = set()
        self._moment: Moment | None = None
        self.steps: list[str] = []

    def use(self, name: object, wish: object) -> str:
        """What the AI gets back. `wish` is the JSON that it wrote."""
        if name not in (LOOK, SEARCH):
            return _error(f"There is no such tool. The tools are {LOOK} and {SEARCH}.")
        try:
            asked = (Nothing if name == LOOK else Wish).model_validate_json(str(wish or "{}"))
        except ValidationError:
            need = "It has no fields." if name == LOOK else "It needs only stock and day."
            return _error(f"The fields are wrong. {need}")
        key = (name, asked.model_dump_json())
        if key in self._asked:
            return _error("You have asked this already. Write your answer now.")
        found = self._look() if isinstance(asked, Nothing) else self._search(asked)
        if "error" not in found:
            self._asked.add(key)
            if name not in self.steps:
                self.steps.append(name)
        return json.dumps(found)

    def _look(self) -> dict[str, Any]:
        lesson = self._lesson
        if lesson.slot is None:
            return {"answer_word_for_word": lesson.text, "example": "not needed"}
        return {
            "mistake": lesson.text,
            "about": {"stock": self._name(lesson.asks.slot), "day": lesson.asks.day},
            "stocks": [f"{name} {way} you {dollars(cents)}" for name, way, cents in self._money()],
            "must_be_in_your_answer": [say.replace("$", "cost you $") for say in lesson.must_say],
        }

    def _search(self, wish: Wish) -> dict[str, Any]:
        if wish.stock not in self._slots:
            return _wrong(f"The stock must be one of {', '.join(self._slots)}.")
        if wish.day > self._now.day:
            return _wrong(f"The try ended on day {self._now.day}. Take this day or an earlier one.")
        if self._moment:
            return _wrong("You have an example already. Write your answer now.")
        slot, usual = self._slots[wish.stock], self._lesson.asks
        # For the mistake itself the example has the numbers of the question.
        same = usual and (slot, wish.day) == (usual.slot, usual.day)
        asks = usual if same else Asks(slot, wish.day, ["week"])
        with self._pool.connection() as connection:
            found = find(connection, self._now, slot, wish.day, asks.same_way)
            versions = self._now.versions
            now = read_facts(connection, versions.prices, self._now.level, wish.day)[slot]
        if found is None:
            return {"example": "Nothing in the past was similar. Answer without an example."}
        self._moment = Moment(found, wish.stock, now, asks.numbers)
        lines, words = example_lines(self._moment)
        return {"example": " ".join(lines), "must_be_in_your_answer": words}

    def _name(self, slot: str) -> str:
        return next(name for name, own in self._slots.items() if own == slot)

    def _money(self) -> list[tuple[str, str, int]]:
        """The stocks with a trade, only if the AI has looked."""
        found = [(name, traded_on(self._now, slot)["profit"]) for name, slot in self._slots.items()]
        return [(name, "cost" if cents < 0 else "made", cents) for name, cents in found if cents]

    def story(self) -> Story:
        """Only what the tools gave back. The check of the text allows nothing else."""
        if self._lesson.slot is None:
            return Story(self._lesson, self._moment)
        money = [Fact(name, dollars(n), -1 if n < 0 else 1, None) for name, _, n in self._money()]
        facts = [*self._lesson.facts, *money]
        return Story(self._lesson._replace(facts=facts), self._moment)


def _wrong(why: str) -> dict[str, Any]:
    return {"error": why}


def _error(why: str) -> str:
    return json.dumps(_wrong(why))
