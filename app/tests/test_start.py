import pytest

from stock_app.__main__ import address


def test_on_this_computer_only_this_computer_can_open_it() -> None:
    assert address({}) == ("127.0.0.1", 8123)


def test_on_databricks_it_uses_the_given_port() -> None:
    assert address({"DATABRICKS_APP_PORT": "8000"}) == ("0.0.0.0", 8000)


def test_a_broken_port_stops_the_start() -> None:
    with pytest.raises(ValueError, match="invalid literal"):
        address({"DATABRICKS_APP_PORT": "abc"})
