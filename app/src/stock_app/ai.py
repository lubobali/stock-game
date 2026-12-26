"""Asks an AI on Databricks. A slow, busy or broken AI is normal here: then the answer is None.

The game never needs an answer. Nothing is asked twice, and after "too many questions" nobody asks
for a minute.
"""

import json
import logging
from collections.abc import Callable
from time import monotonic
from typing import Any, NamedTuple, Protocol
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from databricks.sdk.config import Config

log = logging.getLogger(__name__)

MODEL = "databricks-gpt-oss-120b"
SECONDS = 6
REST = 60

Message = dict[str, Any]


class Reply(NamedTuple):
    """`message` is None if there is no answer, and `why` says the reason in one word."""

    message: Message | None
    why: str | None
    seconds: float


class Ai(Protocol):
    def ask(self, messages: list[Message], tools: list[Message] | None = None) -> Reply: ...


Post = Callable[[str, Message], Message]


class Databricks:
    """`post` sends a question to a model. The tests have their own one."""

    def __init__(
        self, post: Post, clock: Callable[[], float] = monotonic, model: str = MODEL
    ) -> None:
        self._post, self._clock, self._model = post, clock, model
        self._rest_until = float("-inf")

    def ask(self, messages: list[Message], tools: list[Message] | None = None) -> Reply:
        start = self._clock()
        if start < self._rest_until:
            return Reply(None, "busy", 0)
        body = {
            "messages": messages,
            "max_tokens": 900,
            "temperature": 0,
            "reasoning_effort": "low",
            **({"tools": tools} if tools else {}),
        }
        message, why = None, None
        try:
            [choice] = self._post(self._model, body)["choices"]
            message = dict(choice["message"])
        except HTTPError as problem:
            why = "busy" if problem.code == 429 else "error"
        except OSError:  # No connection, or no answer in time
            why = "slow"
        except (LookupError, TypeError, ValueError):
            why = "form"
        if why == "busy":
            self._rest_until = self._clock() + REST
        if why:
            # Only the reason. The question and the answer have prices in them.
            log.warning("no answer of the AI: %s", why)
        return Reply(message, why, self._clock() - start)


def sender(config: Config, seconds: float = SECONDS) -> Post:
    """Asks with the login of the app itself.

    Not with the client of Databricks: after "too many questions" it waits up to a minute.
    """

    def post(model: str, body: Message) -> Message:
        request = Request(
            f"{config.host}/serving-endpoints/{model}/invocations",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", **config.authenticate()},
        )
        with urlopen(request, timeout=seconds) as answer:
            return json.load(answer)

    return post


class NoAi:
    """For our own computer without a login: our own sentences come."""

    def ask(self, messages: list[Message], tools: list[Message] | None = None) -> Reply:
        return Reply(None, "off", 0)


def does_it_answer(ai: Ai) -> str:
    """One line for the log at the start of the app. The question has nothing of the game in it."""
    reply = ai.ask([{"role": "user", "content": "Say yes."}])
    if reply.message is None:
        return f"The AI does not answer: {reply.why}. Our own sentences come."
    return f"The AI answers ({reply.seconds:.1f} s)."
