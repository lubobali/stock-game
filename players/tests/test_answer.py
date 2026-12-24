import json

import pytest
from made_up import moves, reply
from stock_engine.play import Order

from stock_players.answer import REFUSED, SCHEMA, TOO_LONG, WRONG_FORM, read


def test_a_good_answer() -> None:
    answer = read(reply(moves(("A", "buy", 3), ("C", "sell", 1))))
    assert answer.orders == [Order("A", "buy", 3), Order("C", "sell", 1)]
    assert answer.unusable is None
    assert answer.why == "Made up."


def test_no_orders_means_wait() -> None:
    assert read(reply(moves())).orders == []
    assert read(reply(moves())).unusable is None


ORDER = '{"stock": "A", "side": "buy", "shares": 1}'


@pytest.mark.parametrize(
    "content",
    [
        *("I buy 3 shares of A", "", None, "[]", "5", "null", "[" * 100_000),
        *('{"why": "x"}', '{"orders": []}', '{"orders": [], "why": 5}'),
        *('{"orders": {}, "why": "x"}', '{"orders": [5], "why": "x"}'),
        '{"orders": [], "why": "x", "more": 1}',
        '{"orders": [], "orders": [], "why": "x"}',
        '{"orders": [{"stock": "A", "side": "buy"}], "why": "x"}',
        *(
            f'{{"orders": [{ORDER.replace("1", bad)}], "why": "x"}}'
            for bad in ("1.5", "true", '"1"', "null", "NaN", '1, "x": 2', "9" * 5_000)
        ),
        f"```json\n{moves()}\n```",
    ],
)
def test_a_wrong_form_is_a_wait(content: str | None) -> None:
    answer = read(reply(content))
    assert answer.orders == []
    assert answer.unusable == WRONG_FORM


def test_too_long_and_refused_have_their_own_reason() -> None:
    assert read(reply(moves(("A", "buy", 1)), finish="length")).unusable == TOO_LONG
    assert read(reply(moves(), finish="content_filter")).unusable == REFUSED
    refused = reply(None)
    refused["choices"][0]["message"]["refusal"] = "I can't."
    assert read(refused).unusable == REFUSED


def test_orders_against_the_rules_go_to_the_engine_as_they_came() -> None:
    body = reply(moves(("Z", "hold", -1)))
    assert read(body).orders == [Order("Z", "hold", -1)]


def test_the_form_allows_nothing_else() -> None:
    text = json.dumps(SCHEMA)
    assert text.count('"additionalProperties": false') == 2
    assert SCHEMA["required"] == ["orders", "why"]
