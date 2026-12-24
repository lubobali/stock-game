import csv
import json
from pathlib import Path

import httpx
import pytest
from made_up import Service, made_up_level, moves, reply
from stock_pipeline.fingerprint import COLUMNS, version_of

from stock_players import __main__ as program
from stock_players.ask import UnknownChargeError
from stock_players.levels import Level, WrongDataError, read_levels
from stock_players.players import PLAYERS

NAMES = {"LOW", "Lowe's Companies", "C"}


def key_tables() -> dict[str, list[tuple]]:
    levels = [made_up_level(1), made_up_level(2)]
    return {
        "levels": [(lv.number, "A", "LOW", "Lowe's", "2019-01-01", "2020-01-01") for lv in levels],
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


def save(folder: Path, tables: dict[str, list[tuple]]) -> None:
    for name, rows in tables.items():
        with (folder / f"{name}.csv").open("w", newline="") as file:
            csv.writer(file).writerows([COLUMNS[name], *rows])


@pytest.fixture
def key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    tables = key_tables()
    save(tmp_path, tables)
    approved = tmp_path / "approved.json"
    approved.write_text(json.dumps({"rows": {"2": version_of(tables)}}))
    monkeypatch.setattr(program, "APPROVED", approved)
    monkeypatch.setenv("OPENROUTER_API_KEY", "the-key")
    return tmp_path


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
    program.main("new", str(key), str(key / "a.jsonl"))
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
        program.main("play", str(key), str(key / "a.jsonl"), "1", "1", "50")
    assert service.requests == []


def test_a_level_checks_itself() -> None:
    level = made_up_level()
    clues = level.clues | {(1, "A"): level.clues[1, "A"]._replace(risk_word="NAME 2019")}
    with pytest.raises(WrongDataError, match="word"):
        Level(1, level.cents, clues)
    with pytest.raises(WrongDataError, match="clues"):
        Level(1, level.cents, {k: c for k, c in level.clues.items() if k != (20, "A")})
    with pytest.raises(WrongDataError, match="prices"):
        Level(1, level.cents | {(31, "A"): 5}, level.clues)


def test_the_real_approval_is_the_one_of_the_gate() -> None:
    assert json.loads(program.APPROVED.read_text())["rows"].keys() == {"3", "100"}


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
    file = str(key / "answers.jsonl")
    program.main("new", str(key), file)
    program.main("first", str(key), file, "50")
    assert len(service.requests) == 3
    assert len({request["model"] for request in service.requests}) == 3
    program.main("play", str(key), file, "1", "2", "50")
    assert len(service.requests) == 3 * 2 * 29
    capsys.readouterr()
    program.main("report", str(key), file, "2", "2")
    out = capsys.readouterr().out
    # Only the level that was asked for, and only its cost.
    assert out.count("level 2 $10,000.00\n") == 4
    assert "level 1 " not in out
    assert out.count("29 answers, $0.29") == 3
    assert "Everything in this file: $1.74, of this $0.00 is not sure" in out
    assert len(service.requests) == 3 * 2 * 29
    assert "the-key" not in out


@pytest.mark.parametrize("problem", [404, 500])
def test_a_problem_of_one_ai_stops_all(
    key: Path, service: Service, capsys: pytest.CaptureFixture[str], problem: int
) -> None:
    file = str(key / "answers.jsonl")
    program.main("new", str(key), file)
    service.problems["Grok"] = problem
    with pytest.raises(SystemExit):
        program.main("play", str(key), file, "1", "2", "50")
    asked = len(service.requests)
    assert asked < 60  # Without the stop it would be more than 116.
    out = capsys.readouterr().out
    assert "StoppedError" in out
    assert ("OPEN: Grok, level 1, day 1" in out) == (problem == 500)

    service.problems.clear()
    if problem == 500:
        with pytest.raises(UnknownChargeError):
            program.main("play", str(key), file, "1", "2", "50")
        assert len(service.requests) == asked
        program.main("again", str(key), file, "Grok", "1", "1")
    program.main("play", str(key), file, "1", "2", "50")
    assert len(service.requests) == 3 * 2 * 29 + 1


@pytest.mark.parametrize("numbers", [("1", "3"), ("0", "1"), ("2", "1")])
def test_levels_that_dont_exist_are_refused(
    key: Path, service: Service, numbers: tuple[str, str]
) -> None:
    program.main("new", str(key), str(key / "a.jsonl"))
    with pytest.raises(SystemExit, match="no such"):
        program.main("play", str(key), str(key / "a.jsonl"), *numbers, "50")
    assert service.requests == []


def test_a_level_knows_no_names() -> None:
    assert list(Level.__dataclass_fields__) == ["number", "cents", "clues"]
