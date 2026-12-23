import csv
import json
from pathlib import Path

import approve
import pytest
from market import Market

from stock_pipeline.publish import COLUMNS, version_of


def test_the_key_is_read_back_exactly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = Market(None).answer_key("engine-1")
    for name, columns in COLUMNS.items():
        with (tmp_path / f"{name}.csv").open("w", newline="") as file:
            csv.writer(file).writerows([columns, *key[name]])
    monkeypatch.setattr(approve, "LEVEL_COUNTS", (1, 2))
    approve.main(str(tmp_path), "release-1", str(tmp_path / "approved.json"))
    saved = json.loads((tmp_path / "approved.json").read_text())
    one = {name: [row for row in rows if row[0] == 1] for name, rows in key.items()}
    assert saved == {
        "release": "release-1",
        "rows": {"1": version_of(one), "2": version_of(key)},
    }

    monkeypatch.setattr(approve, "LEVEL_COUNTS", (1, 3))
    with pytest.raises(SystemExit, match="all levels"):
        approve.main(str(tmp_path), "release-1", str(tmp_path / "approved.json"))
