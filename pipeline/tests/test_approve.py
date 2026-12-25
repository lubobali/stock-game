import csv
import json
from collections.abc import Callable
from functools import cache
from hashlib import sha256
from pathlib import Path

import approve
import pytest
from market import Market

from stock_pipeline.fingerprint import HISTORY
from stock_pipeline.publish import COLUMNS, version_of
from stock_pipeline.release import WrongFilesError, fingerprints

Key = dict[str, list[tuple]]


@cache
def right_key() -> Key:
    return Market(None).answer_key("engine-1")


@cache
def right_history() -> tuple[tuple, ...]:
    """Every price of every stock, also from the days before the first level."""
    prices = Market(None).key()
    return tuple(
        (stock, str(day), prices.cents[stock][n], prices.volume[stock][n])
        for stock in sorted(prices.cents)
        for n, day in enumerate(prices.days)
    )


class Place:
    def __init__(self, folder: Path) -> None:
        self.key = {name: list(rows) for name, rows in right_key().items()}
        self.history = list(right_history())
        self.folder, self.file = folder / "key", folder / "approved.json"
        self.folder.mkdir()
        files = folder / "files"
        Market(None).write(files)
        content = {"engine": "engine-1", "files": fingerprints(files)}
        manifest = json.dumps(content).encode()
        self.release = files.rename(folder / sha256(manifest).hexdigest())
        (self.release / "manifest.json").write_bytes(manifest)

    def approve(self) -> dict:
        for name, columns in COLUMNS.items():
            with (self.folder / f"{name}.csv").open("w", newline="") as file:
                csv.writer(file).writerows([columns, *self.key[name]])
        with (self.folder / "silver.csv").open("w", newline="") as file:
            csv.writer(file).writerows([HISTORY["silver"], *self.history])
        approve.main(str(self.folder), str(self.release), str(self.file))
        return json.loads(self.file.read_text())


@pytest.fixture
def place(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Place:
    monkeypatch.setattr(approve, "LEVEL_COUNTS", (1, 2))
    return Place(tmp_path)


def test_the_key_is_read_back_exactly(place: Place) -> None:
    one = {name: [row for row in rows if row[0] == 1] for name, rows in place.key.items()}
    assert place.approve() == {
        "release": place.release.name,
        "rows": {"1": version_of(one), "2": version_of(place.key)},
        "history": version_of({"silver": place.history}, HISTORY),
    }


def other_engine(key: Key) -> None:
    key["perfect_answers"] = [(*row[:3], "engine-2", row[4]) for row in key["perfect_answers"]]


def without_day_9(key: Key) -> None:
    key["perfect_orders"] = [row for row in key["perfect_orders"] if row[:2] != (2, 9)]


def wrong_total(key: Key) -> None:
    *others, last = key["perfect_answers"]
    key["perfect_answers"] = [*others, (*last[:4], last[4] + 1)]


@pytest.mark.parametrize(
    "damage",
    [
        *[lambda key, name=name: key[name].pop() for name in COLUMNS],
        *[lambda key, name=name: key[name].append(key[name][0]) for name in COLUMNS],
        without_day_9,
        wrong_total,
        other_engine,
    ],
)
def test_an_incomplete_key_is_refused(place: Place, damage: Callable[[Key], object]) -> None:
    damage(place.key)
    with pytest.raises(SystemExit, match="The key"):
        place.approve()
    assert not place.file.exists()


# No level uses the first day of FFF, but every MAX change of FFF starts there.
FIRST = ("FFF", "2017-01-03")


def without_the_first_day(rows: list[tuple]) -> None:
    rows[:] = [row for row in rows if row[:2] != FIRST]


def another_first_price(rows: list[tuple]) -> None:
    rows[:] = [(*FIRST, row[2] + 1, row[3]) if row[:2] == FIRST else row for row in rows]


@pytest.mark.parametrize(
    "damage",
    [
        list.pop,
        lambda rows: rows.append(rows[0]),
        lambda rows: rows.append(("GGG", *rows[0][1:])),
        without_the_first_day,
        another_first_price,
    ],
)
def test_a_history_that_does_not_fit_is_refused(
    place: Place, damage: Callable[[list[tuple]], object]
) -> None:
    damage(place.history)
    with pytest.raises(SystemExit, match="The history"):
        place.approve()
    assert not place.file.exists()


def test_a_level_with_other_numbers_than_the_history_is_refused(place: Place) -> None:
    *rest, volume = place.key["level_prices"][0]
    place.key["level_prices"][0] = (*rest, volume + 1)
    with pytest.raises(SystemExit, match="another price than a level"):
        place.approve()
    assert not place.file.exists()


def test_a_damaged_release_is_refused(place: Place) -> None:
    (place.release / "new.csv").write_text("x")
    with pytest.raises(WrongFilesError):
        place.approve()
    assert not place.file.exists()


def test_a_damaged_number_in_the_key_stops_without_showing_it(place: Place) -> None:
    place.key["level_prices"][1] = ("marker-987654", *place.key["level_prices"][1][1:])
    with pytest.raises(SystemExit, match=r"level_prices\.csv, line 3 is damaged") as problem:
        place.approve()
    assert "987654" not in str(problem.value)
    assert problem.value.__cause__ is None
