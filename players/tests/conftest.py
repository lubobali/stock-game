"""No test can reach the internet, so a mistake in a test can never cost money."""

import httpx
import pytest


@pytest.fixture(autouse=True)
def _no_internet(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: object) -> None:
        raise AssertionError("a test tried to use the internet")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)
