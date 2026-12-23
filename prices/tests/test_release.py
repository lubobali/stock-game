import json
import shutil
from pathlib import Path

import pytest

from stock_prices.release import BadReleaseError, check_release, make_release
from stock_prices.tables import Table

LEVELS = {"levels": Table(("level", "slot", "stock"), [(1, "A", "AAA"), (1, "B", "BBB")])}


@pytest.fixture
def release(tmp_path: Path) -> Path:
    prices = tmp_path / "yahoo"
    prices.mkdir()
    for stock in ("AAA", "BBB", "OLD"):
        (prices / f"{stock}.csv").write_text(f"Date,Close\n2017-02-01,{len(stock)}\n")
    return make_release(prices, ["AAA", "BBB"], LEVELS, "engine-1", tmp_path / "releases")


def test_a_release_has_exactly_the_planned_files(release: Path) -> None:
    files = sorted(str(file.relative_to(release)) for file in release.rglob("*") if file.is_file())
    assert files == ["levels.csv", "manifest.json", "prices/AAA.csv", "prices/BBB.csv"]
    assert json.loads((release / "manifest.json").read_text())["engine"] == "engine-1"
    check_release(release, release.name)


def test_the_name_is_the_fingerprint_of_the_content(release: Path, tmp_path: Path) -> None:
    again = make_release(tmp_path / "yahoo", ["AAA", "BBB"], LEVELS, "engine-1", tmp_path / "two")
    other = make_release(tmp_path / "yahoo", ["AAA", "BBB"], LEVELS, "engine-2", tmp_path / "two")
    assert again.name == release.name != other.name


def test_one_changed_letter_is_found(release: Path) -> None:
    (release / "prices" / "AAA.csv").write_text("Date,Close\n2017-02-01,4\n")
    with pytest.raises(BadReleaseError, match=r"changed: prices/AAA\.csv"):
        check_release(release, release.name)


def test_a_missing_and_an_additional_file_are_found(release: Path) -> None:
    (release / "prices" / "AAA.csv").rename(release / "prices" / "CCC.csv")
    with pytest.raises(
        BadReleaseError, match=r"missing: prices/AAA\.csv.*not expected: prices/CCC"
    ):
        check_release(release, release.name)


def test_a_changed_manifest_is_found(release: Path) -> None:
    manifest = release / "manifest.json"
    manifest.write_text(manifest.read_text().replace("engine-1", "engine-9"))
    with pytest.raises(BadReleaseError, match="not the expected release"):
        check_release(release, release.name)


def test_a_missing_price_file_stops(tmp_path: Path, release: Path) -> None:
    with pytest.raises(FileNotFoundError, match="DDD"):
        make_release(tmp_path / "yahoo", ["DDD"], LEVELS, "engine-1", tmp_path / "releases")


def test_two_builds_at_the_same_time_both_work(
    release: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, copy, inside = tmp_path / "three", shutil.copyfile, []

    def build() -> Path:
        return make_release(tmp_path / "yahoo", ["AAA", "BBB"], LEVELS, "engine-1", folder)

    def slow_copy(source: Path, target: Path) -> None:
        copy(source, target)
        if not inside:
            inside.append(None)
            inside.append(build())  # The second build starts and ends during the first one.

    monkeypatch.setattr("stock_prices.release.shutil.copyfile", slow_copy)
    assert build() == inside[1]
    check_release(folder / release.name, release.name)
    assert [file.name for file in folder.iterdir()] == [release.name]


def test_a_build_that_stops_leaves_nothing_behind(tmp_path: Path) -> None:
    (tmp_path / "yahoo").mkdir()
    with pytest.raises(FileNotFoundError):
        make_release(tmp_path / "yahoo", ["AAA"], LEVELS, "engine-1", tmp_path / "four")
    assert list((tmp_path / "four").iterdir()) == []
