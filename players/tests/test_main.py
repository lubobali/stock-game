import csv
from pathlib import Path

import httpx
import pytest
from made_up import Service, made_up_level, moves, reply

from stock_players import __main__ as program
from stock_players.levels import Level, read_levels

NAMES = {"LOW", "Lowe's Companies", "C"}


@pytest.fixture
def key(tmp_path: Path) -> Path:
    levels = [made_up_level(1), made_up_level(2)]
    tables = {
        "levels": [("level", "stock", "name"), *((lv.number, "LOW", "Lowe's") for lv in levels)],
        "level_prices": [
            ("level", "slot", "day", "cents"),
            *((lv.number, s, d, c) for lv in levels for (d, s), c in lv.cents.items()),
            *((lv.number, "A", -200, 5) for lv in levels),
        ],
        "level_clues": [
            ("level", "slot", "day", "trend", "low", "high", "activity", "risk", "risk_word"),
            *((lv.number, s, d, *clue) for lv in levels for (d, s), clue in lv.clues.items()),
        ],
    }
    for name, rows in tables.items():
        with (tmp_path / f"{name}.csv").open("w", newline="") as file:
            csv.writer(file).writerows(rows)
    return tmp_path


def test_the_levels_are_read_back_exactly(key: Path) -> None:
    assert read_levels(key, range(1, 3)) == [made_up_level(1), made_up_level(2)]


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


def test_play_and_report_need_no_second_payment(
    key: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    service = Service(lambda _: reply(moves()))
    real = httpx.Client
    monkeypatch.setattr(
        program.httpx,
        "Client",
        lambda transport=None: real(transport=transport or httpx.MockTransport(service)),
    )
    monkeypatch.setenv("OPENROUTER_API_KEY", "the-key")
    file = str(key / "answers.jsonl")
    program.main("play", str(key), file, "1", "2", "50")
    out = capsys.readouterr().out
    assert "All levels are complete." in out
    assert out.count("2 levels, $10,000.00 $10,000.00, broken days 0, 58 answers, $0.58") == 3
    program.main("report", str(key), file, "1", "2")
    assert len(service.requests) == 3 * 2 * 29
    assert "the-key" not in out + capsys.readouterr().out


def test_a_limit_that_is_too_low_ends_with_an_error(
    key: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "the-key")
    with pytest.raises(SystemExit):
        program.main("play", str(key), str(key / "answers.jsonl"), "1", "1", "0.01")
    assert capsys.readouterr().out.count("MoneyLimitError") == 3


def test_a_level_knows_no_names() -> None:
    assert list(Level.__dataclass_fields__) == ["number", "cents", "clues"]
