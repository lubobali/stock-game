import json
from decimal import Decimal

import pytest
from made_up import moves, reply

from stock_players.judge import judge

HIGHEST = Decimal("0.17")
GOOD = reply(moves())


def with_choice(**changes: object) -> dict:
    return GOOD | {"choices": [GOOD["choices"][0] | changes]}


@pytest.mark.parametrize("finish", ["stop", "length", "content_filter"])
def test_a_finished_answer_is_complete(finish: str) -> None:
    judged = judge(200, json.dumps(reply(moves(), finish=finish)), HIGHEST)
    assert (judged.kind, judged.cost) == ("complete", Decimal("0.01"))


def test_an_empty_error_field_is_no_error() -> None:
    assert judge(200, json.dumps(GOOD | {"error": None}), HIGHEST).kind == "complete"
    assert judge(200, json.dumps(with_choice(error=None)), HIGHEST).kind == "complete"


@pytest.mark.parametrize("status", [400, 401, 402, 403, 404, 429, 503])
def test_a_refused_question_is_free(status: int) -> None:
    assert judge(status, "x", HIGHEST)[:2] == ("free", 0)


@pytest.mark.parametrize("status", [201, 302, 408, 500, 502, 504, 524, 529])
def test_every_other_status_is_unknown(status: int) -> None:
    assert judge(status, json.dumps(GOOD), HIGHEST)[:2] == ("unknown", HIGHEST)


@pytest.mark.parametrize(
    "body",
    [
        *({}, [], None, 5, {"error": {"code": 502}}, GOOD | {"error": {"code": 502}}),
        *(GOOD | {"choices": bad} for bad in (None, [], [None], {}, GOOD["choices"] * 2)),
        *(with_choice(finish_reason=bad) for bad in (None, "error", "tool_calls", ["stop"])),
        with_choice(error={"code": 502}),
        *(with_choice(message=bad) for bad in (None, [], {"content": 5}, {"content": ["x"]})),
        GOOD | {"usage": {"completion_tokens": 0, "cost": 0}},
    ],
)
def test_a_problem_of_the_service_never_counts_as_an_answer(body: object) -> None:
    assert judge(200, json.dumps(body), HIGHEST)[:2] == ("unknown", HIGHEST)


@pytest.mark.parametrize("text", ["", "<html>", "[" * 100_000])
def test_a_reply_that_is_no_json_is_unknown(text: str) -> None:
    assert judge(200, text, HIGHEST).kind == "unknown"


@pytest.mark.parametrize("cost", ["NaN", "Infinity", "-1", "-0.5", "true", '"0.01"', "null", "[]"])
def test_a_wrong_cost_counts_as_the_highest(cost: str) -> None:
    text = json.dumps(GOOD).replace('"cost": 0.01', f'"cost": {cost}')
    assert f'"cost": {cost}' in text
    assert judge(200, text, HIGHEST)[:2] == ("complete", HIGHEST)


@pytest.mark.parametrize("usage", ["x", None, [], {}])
def test_a_wrong_usage_counts_as_the_highest(usage: object) -> None:
    assert judge(200, json.dumps(GOOD | {"usage": usage}), HIGHEST).cost == HIGHEST


def test_a_bill_from_the_maker_is_added() -> None:
    usage = {"cost": 0.01, "is_byok": True, "cost_details": {"upstream_inference_cost": 0.05}}
    assert judge(200, json.dumps(GOOD | {"usage": usage}), HIGHEST).cost == Decimal("0.06")
    assert judge(200, json.dumps(GOOD | {"usage": usage | {"cost_details": {}}}), HIGHEST).cost == (
        HIGHEST
    )
