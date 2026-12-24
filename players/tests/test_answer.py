import json

import pytest
from made_up import moves, reply
from stock_engine.play import Order

from stock_players.answer import SCHEMA, read


def test_a_good_answer() -> None:
    answer = read(reply(moves(("A", "buy", 3), ("C", "sell", 1))))
    assert answer.orders == [Order("A", "buy", 3), Order("C", "sell", 1)]
    assert answer.broken is None
    assert answer.why == "Made up."


def test_no_orders_means_wait() -> None:
    assert read(reply(moves())).orders == []
    assert read(reply(moves())).broken is None


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (reply("I buy 3 shares of A"), "no JSON"),
        (reply(None), "empty"),
        (reply(""), "empty"),
        (reply(moves(), finish="length"), "too long"),
        (reply(moves(), finish="content_filter"), "refused"),
        (reply('{"why": "x"}'), "form"),
        (reply("[]"), "form"),
        (reply('{"orders": 5, "why": "x"}'), "form"),
        (reply('{"orders": [5], "why": "x"}'), "form"),
        (reply('{"orders": [{"stock": "A", "side": "buy"}], "why": "x"}'), "form"),
        ({**reply(moves()), "choices": []}, "empty"),
    ],
)
def test_a_broken_answer_is_a_wait_with_a_reason(body: dict, reason: str) -> None:
    answer = read(body)
    assert answer.orders == []
    assert answer.broken is not None
    assert reason in answer.broken


def test_nonsense_in_the_right_form_goes_to_the_engine_as_it_came() -> None:
    content = '{"orders": [{"stock": "Z", "side": "hold", "shares": -1.5}], "why": "x"}'
    assert read(reply(content)).orders == [Order("Z", "hold", -1.5)]


def test_the_form_allows_nothing_else() -> None:
    text = json.dumps(SCHEMA)
    assert text.count('"additionalProperties": false') == 2
    assert SCHEMA["required"] == ["orders", "why"]
