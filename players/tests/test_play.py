import json
from pathlib import Path

import httpx
import pytest
from made_up import Service, made_up_level, moves, reply
from stock_engine.play import Status

from stock_players import text
from stock_players.ask import KeyProblemError, Money, MoneyLimitError, ServiceDownError
from stock_players.play import WrongAnswersError, play_level
from stock_players.players import Player
from stock_players.store import Store

LEVEL = made_up_level()
PLAYER = Player("Claude", "maker/model-1", "maker", 2.0, 10.0)
WORST = text.MAX_TOKENS * 10 / 1e6


class Table:
    """Everything one game needs. A new one on the same file is a program that starts again."""

    def __init__(self, file: Path, service: Service, limit: float = 100) -> None:
        self.file, self.service = file, service
        self.store = Store(file)
        self.money = Money(limit, self.store.spent())
        self.waits: list[float] = []

    def play(self) -> list:
        with self.service.client() as client:
            return play_level(
                LEVEL, PLAYER, client, "the-key", self.store, self.money, self.waits.append
            )


@pytest.fixture
def file(tmp_path: Path) -> Path:
    return tmp_path / "ai" / "answers.jsonl"


def test_a_complete_level_has_29_questions(file: Path) -> None:
    service = Service(lambda n: reply(moves(("A", "buy", 1)) if n == 1 else moves()))
    results = Table(file, service).play()
    assert len(results) == 30
    assert len(service.requests) == 29
    assert results[0].status is Status.PLAYED
    assert results[-1].portfolio.shares("A") == 1
    # The AI sees what the engine counted.
    assert "A: 1 share" in service.requests[1]["messages"][1]["content"]


def test_every_player_gets_the_same_request(file: Path) -> None:
    service = Service()
    Table(file, service).play()
    first = service.requests[0]
    assert first["model"] == "maker/model-1"
    assert first["provider"] == {
        "only": ["maker"],
        "allow_fallbacks": False,
        "require_parameters": True,
        "data_collection": "deny",
        "max_price": {"prompt": 2.0, "completion": 10.0},
    }
    assert "tools" not in first
    rest = {name: value for name, value in first.items() if name not in ("model", "provider")}
    assert rest == text.request(text.question(LEVEL, 1, LEVEL.start()))


def test_nothing_is_paid_twice(file: Path) -> None:
    service = Service()
    first = Table(file, service).play()
    again = Table(file, service)
    assert again.play() == first
    assert len(service.requests) == 29
    assert again.money.spent == pytest.approx(0.29)


def test_money_that_was_set_aside_is_free_again(file: Path) -> None:
    table = Table(file, Service(lambda n: 503 if n == 1 else reply(moves())))
    table.play()
    assert table.money.set_aside == pytest.approx(0)


def test_after_a_stop_it_goes_on_with_the_next_day(file: Path) -> None:
    broken = Service(lambda n: reply(moves()) if n < 11 else 401)
    with pytest.raises(KeyProblemError):
        Table(file, broken).play()
    service = Service()
    assert len(Table(file, service).play()) == 30
    assert len(service.requests) == 19
    assert "Today is day 11 of 30." in service.requests[0]["messages"][1]["content"]


def test_an_answer_is_saved_before_it_is_used(file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def crash(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("stock_players.play.read", crash)
    with pytest.raises(KeyboardInterrupt):
        Table(file, Service()).play()
    assert len(Store(file).answers) == 1


def test_a_half_line_at_the_end_is_reported_and_never_ignored(file: Path) -> None:
    Table(file, Service()).play()
    file.write_text(file.read_text()[:-20])
    with pytest.raises(WrongAnswersError, match="line 29"):
        Store(file)


@pytest.mark.parametrize(
    "content", ["nonsense", moves(("A", "buy", 10**6)), moves(("Z", "buy", 1)), None]
)
def test_a_broken_move_is_a_wait_and_is_not_asked_again(file: Path, content: str | None) -> None:
    service = Service(lambda n: reply(content if n == 3 else moves()))
    results = Table(file, service).play()
    assert [n for n, day in enumerate(results, 1) if day.status is Status.BROKEN] == [3]
    assert results[2].reason
    assert results[2].portfolio.cash == 1_000_000
    assert len(service.requests) == 29


@pytest.mark.parametrize("problem", [429, 500, 503, httpx.ConnectError("x"), {"error": {}}])
def test_only_a_failure_of_the_service_is_tried_again(file: Path, problem: object) -> None:
    service = Service(lambda n: problem if n in (1, 2) else reply(moves()))
    table = Table(file, service)
    assert len(table.play()) == 30
    assert len(service.requests) == 31
    assert table.waits == [2, 4]


def test_an_answer_that_broke_in_the_middle_is_asked_again_and_counted(file: Path) -> None:
    half = reply(moves(), cost=0.05, finish="error")
    table = Table(file, Service(lambda n: half if n == 1 else reply(moves())))
    assert len(table.play()) == 30
    assert table.money.spent == pytest.approx(0.05 + 0.29)
    assert Store(file).spent() == pytest.approx(0.34)


def test_a_service_that_stays_down_stops_the_game(file: Path) -> None:
    table = Table(file, Service(lambda _: 503))
    with pytest.raises(ServiceDownError, match="503"):
        table.play()
    assert table.waits == [2, 4, 8, 16]


@pytest.mark.parametrize("status", [400, 401, 402, 403, 404])
def test_a_wrong_key_or_request_stops_at_once_and_shows_no_text(file: Path, status: int) -> None:
    service = Service(lambda _: status)
    with pytest.raises(KeyProblemError, match=str(status)) as problem:
        Table(file, service).play()
    assert "secret text" not in str(problem.value)
    assert len(service.requests) == 1


def test_it_stops_before_the_money_limit(file: Path) -> None:
    table = Table(file, Service(), limit=WORST + 0.10)
    with pytest.raises(MoneyLimitError):
        table.play()
    assert 0 < table.money.spent <= 0.10
    assert table.money.spent == pytest.approx(0.01 * len(table.service.requests))


def test_an_answer_that_never_came_counts_as_paid(file: Path) -> None:
    """The AI may have worked for it. After a restart it still counts."""
    service = Service(lambda n: httpx.ReadTimeout("x") if n == 1 else reply(moves()))
    table = Table(file, service)
    table.play()
    assert table.money.spent > WORST + 0.29
    assert Store(file).spent() == pytest.approx(table.money.spent)


def test_an_answer_without_a_price_counts_as_the_highest_price(file: Path) -> None:
    body = reply(moves())
    del body["usage"]["cost"]
    table = Table(file, Service(lambda _: body))
    table.play()
    assert table.money.spent > 29 * WORST


def test_answers_for_another_text_or_level_are_refused(
    file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    Table(file, Service()).play()
    monkeypatch.setattr(text, "RULES", text.RULES + " ")
    with pytest.raises(WrongAnswersError, match="another text"):
        Table(file, Service()).play()


def test_a_saved_question_that_is_different_is_refused(file: Path) -> None:
    Table(file, Service()).play()
    lines = [json.loads(line) for line in file.read_text().splitlines()]
    lines[4]["question"] = "0" * 64
    file.write_text("".join(json.dumps(line) + "\n" for line in lines))
    with pytest.raises(WrongAnswersError, match="day 5"):
        Table(file, Service()).play()


def test_a_day_that_is_saved_twice_is_refused(file: Path) -> None:
    Table(file, Service()).play()
    file.write_text(file.read_text() + file.read_text().splitlines()[3] + "\n")
    with pytest.raises(WrongAnswersError, match="twice"):
        Store(file)


def test_the_key_is_only_in_the_header(file: Path) -> None:
    service = Service()
    Table(file, service).play()
    assert service.headers[0]["authorization"] == "Bearer the-key"
    assert "the-key" not in file.read_text() + json.dumps(service.requests)
