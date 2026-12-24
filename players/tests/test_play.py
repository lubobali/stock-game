import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from made_up import Service, made_up_level, moves, reply
from stock_engine.play import Status

from stock_players import text
from stock_players.answer import TOO_LONG, WRONG_FORM
from stock_players.ask import KeyProblemError, ServiceDownError, UnknownChargeError
from stock_players.play import made_with, play_level
from stock_players.players import PLAYERS, Player
from stock_players.store import (
    InUseError,
    MoneyLimitError,
    StoppedError,
    Store,
    WrongAnswersError,
    money_limit,
)

LEVEL = made_up_level()
MODEL = ("maker/model-1", "maker/model-1-20260101", "maker", "Maker", "medium")
PLAYER = Player("Claude", *MODEL, Decimal(2), Decimal(10))
WORST = Decimal(text.MAX_TOKENS * 10) / 1_000_000
CENT = Decimal("0.01")
BUSY = {"error": {"code": 429}}


class Table:
    """Everything one game needs. A new one on the same file is a program that starts again."""

    open: Store | None = None

    def __init__(self, file: Path, service: Service, limit: str = "100") -> None:
        if Table.open:
            Table.open.close()
        new = not file.exists()
        self.service, self.waits = service, []
        self.store = Table.open = Store(file, {"text": 1}, Decimal(limit), new=new)

    def play(self, player: Player = PLAYER, last: int = 29) -> list:
        with self.service.client() as client:
            return play_level(LEVEL, player, client, "the-key", self.store, self.waits.append, last)


@pytest.fixture
def file(tmp_path: Path) -> Path:
    Table.open = None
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


@pytest.mark.parametrize("player", PLAYERS, ids=[player.name for player in PLAYERS])
def test_only_the_model_the_maker_and_the_price_are_different(file: Path, player: Player) -> None:
    body = reply(moves()) | {"model": player.dated_model, "provider": player.provider_name}
    service = Service(lambda _: body)
    Table(file, service).play(player, last=1)
    request = service.requests[0]
    assert request.pop("model") == player.model
    assert request.pop("provider") == {
        "only": [player.provider],
        "allow_fallbacks": False,
        "require_parameters": True,
        "data_collection": "deny",
        "max_price": {
            "prompt": float(player.price_in),
            "completion": float(player.price_out),
            "request": 0,
        },
    }
    assert request.pop("reasoning") == {"effort": player.effort}
    assert request == text.request(text.question(LEVEL, 1, LEVEL.start()))
    assert "tools" not in request


def test_the_four_players_and_how_hard_they_think() -> None:
    assert {player.name: player.effort for player in PLAYERS} == {
        "ChatGPT": "medium",
        "Claude": "medium",
        "Grok": "medium",
        "DeepSeek": "high",  # It has no medium.
    }
    models = made_with("data")["models"]
    assert all(models[player.name][-1] == player.effort for player in PLAYERS)


def test_nothing_is_paid_twice(file: Path) -> None:
    service = Service()
    first = Table(file, service).play()
    again = Table(file, service)
    assert again.play() == first
    assert len(service.requests) == 29
    assert again.store.spent() == 29 * CENT


def test_after_a_refused_key_it_goes_on_with_the_next_day(file: Path) -> None:
    broken = Service(lambda n: reply(moves()) if n < 11 else 401)
    with pytest.raises(KeyProblemError):
        Table(file, broken).play()
    service = Service()
    assert len(Table(file, service).play()) == 30
    assert len(service.requests) == 19
    assert "Today is day 11 of 30." in service.requests[0]["messages"][1]["content"]


def test_a_question_is_on_the_disk_before_it_is_sent(file: Path) -> None:
    seen = []

    def look(_: int) -> dict:
        seen.append([json.loads(line)["event"] for line in file.read_text().splitlines()][-1])
        return reply(moves())

    Table(file, Service(look)).play()
    assert seen == ["asked"] * 29


@pytest.mark.parametrize(
    "problem",
    [
        *(httpx.ReadTimeout("x"), httpx.ReadError("x"), httpx.RemoteProtocolError("x")),
        *(403, 408, 500, 502, {"error": {}}, {}, KeyboardInterrupt()),
    ],
    ids=repr,
)
def test_if_we_dont_know_we_never_ask_again_without_a_person(file: Path, problem: object) -> None:
    class Dead(Service):
        def __call__(self, request: httpx.Request) -> httpx.Response:
            if isinstance(problem, KeyboardInterrupt):
                self.requests.append({})
                raise problem
            return super().__call__(request)

    service = Dead(lambda _: problem)
    with pytest.raises((UnknownChargeError, KeyboardInterrupt)):
        Table(file, service).play()
    assert len(service.requests) == 1

    after = Service()
    table = Table(file, after)
    with pytest.raises(UnknownChargeError):
        table.play()
    assert after.requests == []
    assert WORST < table.store.spent() < WORST + 3 * CENT

    table.store.ask_again(("Claude", 1, 1))
    assert len(Table(file, after).play()) == 30
    assert len(after.requests) == 29
    # The first question stays counted, because maybe we paid for it.
    assert Table.open.spent() > WORST + 29 * CENT


def test_only_an_open_question_can_be_asked_again(file: Path) -> None:
    table = Table(file, Service())
    table.play()
    with pytest.raises(ValueError, match="open"):
        table.store.ask_again(("Claude", 1, 1))


def test_a_second_program_is_refused(file: Path) -> None:
    table = Table(file, Service())
    program = (
        "import sys; from pathlib import Path; from stock_players.store import Store;"
        "Store(Path(sys.argv[1]), {'text': 1})"
    )
    run = [sys.executable, "-c", program, str(file)]
    second = subprocess.run(run, capture_output=True, text=True, check=False)
    assert "InUseError" in second.stderr
    with pytest.raises(InUseError):
        Store(file, {"text": 1})
    table.store.close()
    assert subprocess.run(run, capture_output=True, check=False).returncode == 0


def test_a_new_file_must_be_wanted(file: Path) -> None:
    with pytest.raises(WrongAnswersError, match="missing"):
        Store(file, {"text": 1})
    Table(file, Service())
    Table.open.close()
    with pytest.raises(WrongAnswersError, match="already"):
        Store(file, {"text": 1}, new=True)
    with pytest.raises(WrongAnswersError, match="jsonl"):
        Store(file.with_name("answers.txt"), {"text": 1}, new=True)
    assert file.stat().st_mode & 0o777 == 0o600


def damage(name: str, lines: list[bytes]) -> bytes:
    last = lines[-1].replace(b"buy", b"sell")
    changed = {
        "no last newline": b"".join(lines)[:-1],
        "half a line": b"".join(lines)[:-30],
        "a day is missing": b"".join(lines[:9] + lines[11:]),
        "a changed answer": b"".join([*lines[:-1], last]),
        "a line twice": b"".join([*lines, lines[-1]]),
        "nonsense": b"".join([*lines, b"5\n"]),
        "empty": b"",
    }
    return changed[name]


@pytest.mark.parametrize(
    "name",
    [
        *("no last newline", "half a line", "a day is missing", "a changed answer"),
        *("a line twice", "nonsense", "empty"),
    ],
)
def test_a_damaged_file_stops_before_any_question(file: Path, name: str) -> None:
    Table(file, Service(lambda n: reply(moves(("A", "buy", 1))))).play(last=9)
    good = file.read_bytes()
    bad = damage(name, good.splitlines(keepends=True))
    assert bad != good
    copy = file.with_name("answers.copy.jsonl")
    # Only one of the two files is damaged, then both in the same way.
    file.write_bytes(bad)
    with pytest.raises(WrongAnswersError, match="different"):
        Table(file, Service())
    copy.write_bytes(bad)
    with pytest.raises(WrongAnswersError):
        Table(file, Service())
    copy.unlink()
    with pytest.raises(WrongAnswersError, match="missing"):
        Table(file, Service())


def test_answers_made_with_something_else_are_refused(file: Path) -> None:
    Table(file, Service()).store.close()
    with pytest.raises(WrongAnswersError, match="another text"):
        Store(file, {"text": 2})


def test_an_answer_for_another_question_is_refused(file: Path) -> None:
    Table(file, Service()).play(last=3)
    table = Table(file, Service())
    with pytest.raises(WrongAnswersError, match="another question"):
        table.play(PLAYER._replace(provider="other"))


@pytest.mark.parametrize("wrong", [{"model": "maker/other"}, {"provider": "Other"}])
def test_an_answer_from_another_model_or_provider_stops_the_game(file: Path, wrong: dict) -> None:
    service = Service(lambda _: reply(moves()) | wrong)
    for _ in range(2):
        with pytest.raises(WrongAnswersError, match="another model"):
            Table(file, service).play()
    assert len(service.requests) == 1


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (reply("nonsense"), WRONG_FORM),
        (reply(moves(), finish="length"), TOO_LONG),
        (reply(moves(("A", "buy", 10**6))), "not enough cash"),
        (reply(moves(("Z", "buy", 1))), "unknown stock"),
    ],
)
def test_a_mistake_of_the_ai_is_a_wait_and_is_not_asked_again(
    file: Path, body: dict, reason: str
) -> None:
    service = Service(lambda n: body if n == 3 else reply(moves()))
    results = Table(file, service).play()
    assert [n for n, day in enumerate(results, 1) if day.status is Status.BROKEN] == [3]
    assert reason in results[2].reason
    assert results[2].portfolio.cash == 1_000_000
    assert len(service.requests) == 29


@pytest.mark.parametrize("problem", [429, 503, httpx.ConnectError("x"), httpx.ConnectTimeout("x")])
def test_a_question_that_was_surely_free_is_tried_again(file: Path, problem: object) -> None:
    service = Service(lambda n: problem if n in (1, 2) else reply(moves()))
    table = Table(file, service)
    assert len(table.play()) == 30
    assert len(service.requests) == 31
    assert table.waits == [2, 4]
    assert table.store.spent() == 29 * CENT


def test_it_waits_as_long_as_the_service_wants(file: Path) -> None:
    def answer(n: int) -> object:
        waits = {1: "30", 2: "soon"}
        return (
            httpx.Response(429, headers={"retry-after": waits[n]}, json=BUSY)
            if n < 3
            else reply(moves())
        )

    table = Table(file, Service(answer))
    table.play(last=1)
    assert table.waits == [30, 4]
    long = Table(
        file, Service(lambda _: httpx.Response(429, headers={"retry-after": "9999"}, json=BUSY))
    )
    with pytest.raises(ServiceDownError):
        long.play()
    assert long.waits == []


def test_a_service_that_stays_down_stops_the_game(file: Path) -> None:
    table = Table(file, Service(lambda _: 503))
    with pytest.raises(ServiceDownError, match="503"):
        table.play()
    assert table.waits == [2, 4, 8, 16]
    assert table.store.spent() == 0


@pytest.mark.parametrize("status", [400, 401, 402, 404])
def test_a_wrong_key_or_request_stops_at_once_and_shows_no_text(file: Path, status: int) -> None:
    service = Service(lambda _: status)
    with pytest.raises(KeyProblemError, match=str(status)) as problem:
        Table(file, service).play()
    assert "secret text" not in str(problem.value)
    assert len(service.requests) == 1


def test_it_stops_before_the_money_limit(file: Path) -> None:
    table = Table(file, Service(), limit="0.30")
    with pytest.raises(MoneyLimitError):
        table.play()
    assert 5 < len(table.service.requests) < 15
    assert table.store.spent() == CENT * len(table.service.requests)
    # What was spent before counts after a new start, too.
    with pytest.raises(MoneyLimitError):
        Table(file, table.service, limit="0.30").play()
    assert table.store.spent() == CENT * len(table.service.requests)


@pytest.mark.parametrize("limit", ["nan", "inf", "-inf", "0", "-5", "", "ten"])
def test_only_a_real_limit_is_accepted(limit: str) -> None:
    with pytest.raises(ValueError, match="limit"):
        money_limit(limit)
    assert money_limit("9.50") == Decimal("9.5")


def test_without_a_limit_nothing_can_be_asked(file: Path) -> None:
    table = Table(file, Service())
    table.store.limit = None
    with pytest.raises(MoneyLimitError):
        table.play()
    assert table.service.requests == []


def test_an_answer_that_costs_too_much_is_saved_and_stops_everything(file: Path) -> None:
    table = Table(file, Service(lambda _: reply(moves(), cost=5)))
    with pytest.raises(UnknownChargeError, match="more than possible"):
        table.play()
    assert table.store.spent() == 5
    assert table.store.answer(("Claude", 1, 1))
    again = Table(file, Service()).store
    assert again.too_expensive() == [("Claude", 1, 1)]
    again.accept(("Claude", 1, 1))
    with pytest.raises(ValueError, match="too much"):
        again.accept(("Claude", 1, 1))
    assert Table(file, Service()).store.too_expensive() == []


def test_a_question_that_is_asked_again_must_be_the_same(file: Path) -> None:
    with pytest.raises(UnknownChargeError):
        Table(file, Service(lambda _: 500)).play()
    table = Table(file, Service())
    table.store.ask_again(("Claude", 1, 1))
    with pytest.raises(WrongAnswersError, match="another question"):
        table.play(PLAYER._replace(price_in=Decimal(3)))
    assert table.service.requests == []


def test_another_way_to_the_same_file_is_the_same_file(file: Path) -> None:
    Table(file, Service())
    other = file.parent.with_name("other")
    other.mkdir()
    for name in (file.name, "answers.copy.jsonl"):
        (other / name).symlink_to(file.parent / name)
    with pytest.raises(InUseError):
        Store(other / file.name, {"text": 1})


def test_if_the_disk_is_full_nothing_is_sent(file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    table = Table(file, Service())
    monkeypatch.setattr("stock_players.store.os.write", lambda *_: 0)
    with pytest.raises(OSError, match="full"):
        table.play()
    assert table.service.requests == []
    with pytest.raises(StoppedError):
        table.play()


def test_the_key_is_only_in_the_header(file: Path) -> None:
    service = Service()
    Table(file, service).play()
    assert service.headers[0]["authorization"] == "Bearer the-key"
    assert "the-key" not in file.read_text() + json.dumps(service.requests)
