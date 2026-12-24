import csv
import json
from pathlib import Path

import pytest
from ai_games import all_games, made_up_game, perfect, save_release
from approve_ai import main

from stock_pipeline.ai_play import WrongMovesError
from stock_pipeline.fingerprint import COLUMNS, version_of
from stock_pipeline.perfect import SLOTS
from stock_pipeline.release import WrongFilesError

LEVELS = (1, 2)


@pytest.fixture
def key(tmp_path: Path) -> Path:
    """The answer key of the made-up levels, and the approved fingerprint of its rows."""
    prices = [
        (level, slot, day, "2020-01-01", cents, 5)
        for level in LEVELS
        for day, row in enumerate(made_up_game(level).prices, 1)
        for slot, cents in zip(SLOTS, row, strict=True)
    ]
    tables = {
        "levels": [(lv, "A", "AAA", "One", "2020-01-01", "2020-02-01") for lv in LEVELS],
        "level_prices": prices,
        "level_clues": [(lv, "A", 1, 1, 1, 2, None, 1, "low") for lv in LEVELS],
        "perfect_answers": [perfect(level) for level in LEVELS],
        "perfect_orders": [(lv, 1, None, "wait", 0) for lv in LEVELS],
    }
    folder = tmp_path / "key"
    folder.mkdir()
    for name, rows in tables.items():
        with (folder / f"{name}.csv").open("w", newline="") as file:
            csv.writer(file).writerows([COLUMNS[name], *rows])
    (tmp_path / "approved.json").write_text(json.dumps({"rows": {"2": version_of(tables)}}))
    return folder


def test_a_good_release_is_approved(
    key: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    release = save_release(tmp_path, *all_games(LEVELS))
    main(str(key), str(release), str(tmp_path))
    approved = json.loads((tmp_path / "approved_ai.json").read_text())
    assert approved == {"release": release.name}
    assert "2 open levels" in capsys.readouterr().out


def test_a_wrong_release_is_never_approved(key: Path, tmp_path: Path) -> None:
    moves, games = all_games(LEVELS)
    wrong = save_release(tmp_path, moves, [games[0]._replace(total=5), *games[1:]])
    with pytest.raises(WrongMovesError, match="another total"):
        main(str(key), str(wrong), str(tmp_path))
    changed = save_release(tmp_path, moves, games)
    (changed / "moves.csv").write_text("")
    with pytest.raises(WrongFilesError):
        main(str(key), str(changed), str(tmp_path))
    assert not (tmp_path / "approved_ai.json").exists()


def test_a_key_with_other_prices_is_refused(key: Path, tmp_path: Path) -> None:
    release = save_release(tmp_path, *all_games(LEVELS))
    (tmp_path / "approved.json").write_text(json.dumps({"rows": {"2": "0" * 64}}))
    with pytest.raises(SystemExit, match="not the approved"):
        main(str(key), str(release), str(tmp_path))
