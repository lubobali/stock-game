import pytest

from stock_app.__main__ import address, ai_for
from stock_app.ai import Databricks, NoAi


def test_on_this_computer_only_this_computer_can_open_it() -> None:
    assert address({}) == ("127.0.0.1", 8123)


def test_on_databricks_it_uses_the_given_port() -> None:
    assert address({"DATABRICKS_APP_PORT": "8000"}) == ("0.0.0.0", 8000)


def test_a_broken_port_stops_the_start() -> None:
    with pytest.raises(ValueError, match="invalid literal"):
        address({"DATABRICKS_APP_PORT": "abc"})


def test_only_with_a_login_there_is_an_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.com")
    monkeypatch.setenv("DATABRICKS_TOKEN", "made-up")
    assert isinstance(ai_for({}), NoAi)
    assert isinstance(ai_for({"LAKEBASE_ENDPOINT": "one"}), Databricks)
