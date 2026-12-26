"""The AI is slow, busy or broken: the game gets None and the reason, and never waits long."""

import json
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from time import monotonic, sleep
from types import SimpleNamespace

import pytest

from stock_app.ai import MODEL, REST, Databricks, NoAi, Reply, does_it_answer, sender

QUESTION = [{"role": "user", "content": "Hello"}]
GOOD = {"choices": [{"message": {"role": "assistant", "content": "Hi"}}]}


class Server:
    """Stands for Databricks. `answer` gives the status and the body."""

    def __init__(self) -> None:
        self.answer: Callable[[], tuple[int, bytes]] = lambda: (200, json.dumps(GOOD).encode())
        self.asked: list[tuple[str, str, dict]] = []


@pytest.fixture
def server() -> Iterator[tuple[Server, str]]:
    state = Server()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state.asked.append((self.path, self.headers["Authorization"], body))
            status, content = state.answer()
            try:
                self.send_response(status)
                self.send_header("Retry-After", "60")
                self.end_headers()
                self.wfile.write(content)
            except BrokenPipeError:
                pass

        def log_message(self, *_: object) -> None:
            pass

    web = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=web.serve_forever).start()
    yield state, f"http://127.0.0.1:{web.server_port}"
    web.shutdown()
    web.server_close()


def ai_for(address: str, clock: Callable[[], float] = monotonic) -> Databricks:
    login = SimpleNamespace(host=address, authenticate=lambda: {"Authorization": "Bearer key"})
    return Databricks(sender(login, seconds=0.5), clock)


def test_a_good_answer(server: tuple[Server, str]) -> None:
    state, address = server
    tools = [{"type": "function"}]
    reply = ai_for(address).ask(QUESTION, tools)
    assert (reply.message["content"], reply.why) == ("Hi", None)
    [(path, login, body)] = state.asked
    assert (path, login) == (f"/serving-endpoints/{MODEL}/invocations", "Bearer key")
    assert (body["messages"], body["tools"]) == (QUESTION, tools)
    ai_for(address).ask(QUESTION)
    assert "tools" not in state.asked[-1][2]


@pytest.mark.parametrize(
    ("status", "content", "why"),
    [
        (500, b"{}", "error"),
        (403, b"{}", "error"),
        (200, b"<html>", "form"),
        (200, b"[]", "form"),
        (200, b'{"choices": []}', "form"),
        (200, b'{"choices": [{"message": null}]}', "form"),
        (200, b"\xff\xfe\xfa", "form"),
    ],
)
def test_a_broken_answer(server: tuple[Server, str], status: int, content: bytes, why: str) -> None:
    server[0].answer = lambda: (status, content)
    reply = ai_for(server[1]).ask(QUESTION)
    assert (reply.message, reply.why) == (None, why)


def test_a_slow_answer_is_not_awaited(server: tuple[Server, str]) -> None:
    def slowly() -> tuple[int, bytes]:
        sleep(1.5)
        return 200, b"{}"

    server[0].answer = slowly
    start = monotonic()
    assert ai_for(server[1]).ask(QUESTION).why == "slow"
    assert monotonic() - start < 1.2


def test_after_too_many_questions_nobody_asks_for_a_minute(server: tuple[Server, str]) -> None:
    state, address = server
    now = [100.0]
    ai = ai_for(address, lambda: now[0])
    state.answer = lambda: (429, b"{}")
    start = monotonic()
    assert ai.ask(QUESTION).why == "busy"
    assert monotonic() - start < 1  # Although the server says: come back in 60 seconds.
    state.answer = lambda: (200, json.dumps(GOOD).encode())
    now[0] += REST - 1
    assert ai.ask(QUESTION).why == "busy"
    assert len(state.asked) == 1
    now[0] += 1
    assert ai.ask(QUESTION).message["content"] == "Hi"


def test_without_a_connection() -> None:
    assert ai_for("http://127.0.0.1:1").ask(QUESTION).why == "slow"


def test_the_log_has_no_question(
    server: tuple[Server, str], caplog: pytest.LogCaptureFixture
) -> None:
    server[0].answer = lambda: (400, b'{"message": "Hello $12.34"}')
    ai_for(server[1]).ask(QUESTION)
    assert caplog.messages == ["no answer of the AI: error"]


def test_without_a_login_there_is_no_ai() -> None:
    assert NoAi().ask(QUESTION).message is None


@pytest.mark.parametrize(
    ("reply", "said"),
    [
        (Reply({"content": "yes"}, None, 0.5), "The AI answers (0.5 s)."),
        (Reply(None, "error", 1), "The AI does not answer: error. Our own sentences come."),
    ],
)
def test_the_app_says_at_the_start_if_the_ai_answers(reply: Reply, said: str) -> None:
    class One:
        def ask(self, messages: list, tools: list | None = None) -> Reply:
            return reply

    assert does_it_answer(One()) == said
