import csv
import json
import time
from pathlib import Path

import httpx
import pytest
from made_up import Service, made_up_level, moves, reply
from stock_pipeline.fingerprint import COLUMNS, HISTORY, version_of

from stock_players import __main__ as program
from stock_players.ask import UnknownChargeError
from stock_players.levels import SLOTS, History, Level, WrongDataError, read_levels
from stock_players.players import PLAYERS
from stock_players.store import InUseError, MoneyLimitError, WrongAnswersError

NAMES = {"LOW", "Lowe's Companies", "C"}


def key_tables() -> dict[str, list[tuple]]:
    levels = [made_up_level(1), made_up_level(2)]
    return {
        "levels": [
            (lv.number, slot, f"{lv.number}{slot}", name, "2019-12-05", str(lv.history.days[-1]))
            for lv in levels
            for slot, name in zip(SLOTS, ("Lowe's", "LOW", "Other", "More", "Last"), strict=True)
        ],
        "level_prices": [
            *(
                (lv.number, s, d, "2019-01-01", c, 7)
                for lv in levels
                for (d, s), c in lv.cents.items()
            ),
            *((lv.number, "A", -200, "2018-01-01", 5, 7) for lv in levels),
        ],
        "level_clues": [
            (lv.number, s, d, *clue) for lv in levels for (d, s), clue in lv.clues.items()
        ],
        "perfect_answers": [(1, "round", 10_000_000, "engine", 5)],
        "perfect_orders": [(1, 1, "A", "buy", 3)],
    }


def history() -> dict[str, list[tuple]]:
    """Both levels in one: every level has its own five stocks."""
    return {
        "silver": [
            (f"{lv.number}{slot}", str(day), row[place], 7)
            for lv in (made_up_level(1), made_up_level(2))
            for day, row in zip(lv.history.days, lv.history.rows, strict=True)
            for place, slot in enumerate(SLOTS)
        ]
    }


def save(folder: Path, tables: dict[str, list[tuple]]) -> None:
    for name, rows in tables.items():
        with (folder / f"{name}.csv").open("w", newline="") as file:
            csv.writer(file).writerows([(COLUMNS | HISTORY)[name], *rows])


@pytest.fixture
def key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    tables = key_tables()
    folder = tmp_path / "key"
    folder.mkdir()
    save(folder, tables | history())
    approved = tmp_path / "approved.json"
    approved.write_text(
        json.dumps({"rows": {"2": version_of(tables)}, "history": version_of(history(), HISTORY)})
    )
    monkeypatch.setattr(program, "APPROVED", approved)
    monkeypatch.setenv("OPENROUTER_API_KEY", "the-key")
    return folder


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> Service:
    """Each AI answers with its own model name."""
    by_model = {player.model: player for player in PLAYERS}
    found = Service()
    found.problems = {}

    def answer(_: int) -> object:
        request = found.requests[-1]
        player = by_model[request["model"]]
        body = reply(moves()) | {"model": player.dated_model, "provider": player.provider_name}
        return found.problems.get(player.name, body)

    found.answer = answer
    real = httpx.Client
    monkeypatch.setattr(
        program.httpx,
        "Client",
        lambda transport=None: real(transport=transport or httpx.MockTransport(found)),
    )
    return found


def test_the_levels_are_read_back_exactly(key: Path) -> None:
    levels, _ = read_levels(key, program.APPROVED)
    assert levels == [made_up_level(1), made_up_level(2)]


@pytest.mark.parametrize("change", ["double", "missing", "other price", "other word"])
def test_data_that_is_not_approved_is_refused(key: Path, service: Service, change: str) -> None:
    program.main("new", str(key))
    tables = key_tables()
    prices, clues = tables["level_prices"], tables["level_clues"]
    if change == "double":
        prices.append(prices[0])
    elif change == "missing":
        clues.pop()
    elif change == "other price":
        prices[0] = (*prices[0][:4], prices[0][4] + 1, 7)
    else:
        clues[0] = (*clues[0][:-1], "NAME 2019")
    save(key, tables)
    with pytest.raises(WrongDataError):
        program.main("play", str(key), "1", "1", "50")
    assert service.requests == []


def test_a_level_checks_itself() -> None:
    level = made_up_level()
    clues = level.clues | {(1, "A"): level.clues[1, "A"]._replace(risk_word="NAME 2019")}
    with pytest.raises(WrongDataError, match="word"):
        Level(1, level.cents, clues, level.history)
    with pytest.raises(WrongDataError, match="clues"):
        Level(
            1, level.cents, {k: c for k, c in level.clues.items() if k != (20, "A")}, level.history
        )
    with pytest.raises(WrongDataError, match="prices"):
        Level(1, level.cents | {(31, "A"): 5}, level.clues, level.history)
    with pytest.raises(WrongDataError, match="history"):
        Level(1, level.cents, level.clues, made_up_level(2).history)


def test_the_real_approval_is_the_one_of_the_gate() -> None:
    assert json.loads(program.APPROVED.read_text())["rows"].keys() == {"3", "100"}
    assert len(json.loads(program.APPROVED.read_text())["history"]) == 64


@pytest.mark.parametrize("secret", ["LOW", "Lowe's Companies", "2019", "2019-03-01"])
def test_a_name_or_a_date_is_found(secret: str) -> None:
    clean = "low 20.19, price 2019.55, total 1999.00, C: 3 shares"
    assert program.secrets_in(clean, NAMES) == []
    assert program.secrets_in(f"{clean} {secret} x", NAMES)


def test_check_finds_a_name_in_a_text(
    key: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    program.main("check", str(key))
    assert "2 levels, 116 texts" in capsys.readouterr().out
    monkeypatch.setattr(program.text, "RULES", program.text.RULES + " Buy LOW.")
    with pytest.raises(SystemExit):
        program.main("check", str(key))


def test_first_play_and_report(
    key: Path, service: Service, capsys: pytest.CaptureFixture[str]
) -> None:
    program.main("new", str(key))
    program.main("first", str(key), "50")
    assert len(service.requests) == 4
    assert len({request["model"] for request in service.requests}) == 4
    program.main("play", str(key), "1", "2", "50")
    assert len(service.requests) == 4 * 2 * 29
    capsys.readouterr()
    program.main("report", str(key), "2", "2")
    out = capsys.readouterr().out
    # Only the level that was asked for, and only its cost.
    assert out.count("level 2 $10,000.00\n") == 5
    assert "level 1 " not in out
    assert out.count("29 answers, $0.2900") == 4
    assert "All answers together: $2.3200, of this $0.0000 is not sure" in out
    assert len(service.requests) == 4 * 2 * 29
    assert "the-key" not in out


@pytest.mark.parametrize(
    "values",
    [
        *(("play", "1", "3"), ("play", "1", "2", "9", "9"), ("play",), ("first",)),
        *(("first", "0.01", "100"), ("report", "1"), ("again", "Grok", "1"), ("new", "x"), ("x",)),
    ],
)
def test_a_missing_or_extra_value_stops_the_command(
    key: Path, service: Service, values: tuple[str, ...]
) -> None:
    program.main("new", str(key))
    with pytest.raises(SystemExit, match="COMMAND"):
        program.main(values[0], str(key), *values[1:])
    assert service.requests == []


def test_the_first_answers_must_fit_in_the_limit_together(key: Path, service: Service) -> None:
    program.main("new", str(key))
    with pytest.raises(MoneyLimitError):
        program.main("first", str(key), "0.40")
    assert service.requests == []


def test_the_first_answers_are_shown_one_by_one(
    key: Path, service: Service, capsys: pytest.CaptureFixture[str]
) -> None:
    good = service.answer

    def answer(n: int) -> object:
        body = good(n)
        name = body["provider"]
        if name == "OpenAI":
            return body | {"choices": reply("nonsense")["choices"]}
        if name == "Anthropic":
            return body | {"choices": reply(moves(("A", "sell", 1)))["choices"]}
        if name == "Fireworks":
            return body
        return httpx.Response(403, json={"error": {"metadata": {"error_type": "refusal"}}})

    service.answer = answer
    program.main("new", str(key))
    program.main("first", str(key), "50")
    out = capsys.readouterr().out
    assert "ChatGPT: PROBLEM, the answer had the wrong form, $0.0100" in out
    assert "Claude: PROBLEM, orders against the rules, $0.0100" in out
    assert "Grok: PROBLEM, the AI or its filter refused to answer" in out
    assert "from openai/gpt-6.2-sol-20261117 at OpenAI" in out
    assert "level 1 not complete, 1 days" in out
    assert "Grok: PROBLEM, the AI or its filter refused to answer, at most $" in out
    # Nobody gets a second chance.
    program.main("first", str(key), "50")
    assert len(service.requests) == 4


def test_play_needs_the_first_answers_and_the_levels_before(key: Path, service: Service) -> None:
    program.main("new", str(key))
    with pytest.raises(WrongAnswersError, match="first"):
        program.main("play", str(key), "1", "1", "50")
    program.main("first", str(key), "50")
    with pytest.raises(WrongAnswersError, match="before"):
        program.main("play", str(key), "2", "2", "50")
    assert len(service.requests) == 4


@pytest.mark.parametrize("wrong", ["cost", "provider", "refusal of another provider"])
def test_after_a_strange_answer_a_person_must_look_first(
    key: Path, service: Service, capsys: pytest.CaptureFixture[str], wrong: str
) -> None:
    good = service.answer
    bad = {"usage": {"cost": 0.9}} if wrong == "cost" else {"provider": "Other"}
    details = {"error_type": "refusal", "provider_name": "Other"}
    refusal = httpx.Response(403, json={"error": {"metadata": details}})

    def answer(n: int) -> object:
        if n == 1 and wrong.startswith("refusal"):
            return refusal
        return good(n) | (bad if n == 1 else {})

    service.answer = answer
    program.main("new", str(key))
    with pytest.raises(SystemExit):
        program.main("first", str(key), "50")
    out = capsys.readouterr().out
    assert ("TOO EXPENSIVE" if wrong == "cost" else "NOT USED") in out
    asked = len(service.requests)
    for command in (("first", "50"), ("play", "1", "2", "50")):
        with pytest.raises((UnknownChargeError, WrongAnswersError)):
            program.main(command[0], str(key), *command[1:])
    assert len(service.requests) == asked


@pytest.mark.parametrize("problem", [404, 500])
def test_a_slow_problem_of_one_ai_stops_all_on_the_same_day(
    key: Path, service: Service, capsys: pytest.CaptureFixture[str], problem: int
) -> None:
    program.main("new", str(key))
    program.main("first", str(key), "50")
    good = service.answer

    def answer(n: int) -> object:
        if service.requests[n - 1]["model"].startswith("x-ai") and n > 12:
            time.sleep(0.3)
            return problem
        return good(n)

    service.answer = answer
    with pytest.raises(SystemExit):
        program.main("play", str(key), "1", "2", "50")
    asked = len(service.requests)
    assert asked == 4 * 4
    out = capsys.readouterr().out
    assert ("OPEN: Grok, level 1, day 4" in out) == (problem == 500)

    service.answer = good
    if problem == 500:
        with pytest.raises(UnknownChargeError):
            program.main("play", str(key), "1", "2", "50")
        assert len(service.requests) == asked
        program.main("again", str(key), "Grok", "1", "4")
    program.main("play", str(key), "1", "2", "50")
    assert len(service.requests) == 4 * 2 * 29 + 1


@pytest.mark.parametrize("numbers", [("1", "3"), ("0", "1"), ("2", "1")])
def test_levels_that_dont_exist_are_refused(
    key: Path, service: Service, numbers: tuple[str, str]
) -> None:
    program.main("new", str(key))
    with pytest.raises(SystemExit, match="no such"):
        program.main("play", str(key), *numbers, "50")
    assert service.requests == []


def test_a_wrong_number_in_the_data_is_never_shown(key: Path) -> None:
    file = key / "level_prices.csv"
    file.write_text(file.read_text().replace(",7\n", ",SECRET\n", 1))
    with pytest.raises(WrongDataError, match=r"level_prices.csv, line 2, volume") as problem:
        program.main("check", str(key))
    assert "SECRET" not in str(problem.value)


def test_other_errors_are_shown_without_their_text(
    key: Path,
    service: Service,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    program.main("new", str(key))

    def crash(*_: object, **__: object) -> None:
        raise ValueError("SECRET 123.45")

    monkeypatch.setattr(program, "play_level", crash)
    monkeypatch.setattr(program, "_saved_days", lambda *_: [])
    with pytest.raises(SystemExit):
        program.main("first", str(key), "50")
    out = capsys.readouterr().out
    assert "ValueError" in out
    assert "SECRET" not in out


def test_the_file_stays_locked_while_answers_are_on_the_way(
    key: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    program.main("new", str(key))

    def interrupt(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(program, "run", interrupt)
    with pytest.raises(KeyboardInterrupt):
        program.main("report", str(key), "1", "1")
    with pytest.raises(InUseError):
        program.main("report", str(key), "1", "1")


def test_a_level_knows_no_names() -> None:
    assert list(Level.__dataclass_fields__) == ["number", "cents", "clues", "history"]
    assert History._fields == ("days", "rows")


def test_another_history_than_the_approved_one_is_refused(key: Path) -> None:
    rows = history()["silver"]
    save(key, {"silver": [(*rows[0][:2], rows[0][2] + 1, 7), *rows[1:]]})
    with pytest.raises(WrongDataError, match="approved"):
        read_levels(key, program.APPROVED)
