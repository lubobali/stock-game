"""The package of the engine in this folder is exactly the approved engine."""

from importlib.metadata import version
from pathlib import Path
from zipfile import ZipFile

import pytest
import stock_engine
from fingerprint import CopyError, check_copy
from pack_engine import APP, PACKAGES, pack
from stock_engine.game_round import GameRound
from stock_engine.play import Order, play_round

SOURCE = APP.parent / "engine" / "src"


def code_in(package: Path) -> dict[str, bytes]:
    with ZipFile(package) as files:
        return {
            name: files.read(name)
            for name in files.namelist()
            if ".dist-info/" not in name and not name.endswith("/")
        }


def test_every_file_is_the_same_as_in_the_approved_engine() -> None:
    check_copy(APP.parent)
    (package,) = PACKAGES.iterdir()
    source = {
        file.relative_to(SOURCE).as_posix(): file.read_bytes()
        for file in SOURCE.rglob("*")
        if file.is_file() and "__pycache__" not in file.parts and file.name != ".DS_Store"
    }
    assert code_in(package) == source


def test_the_app_uses_the_package_and_not_the_folder_next_to_it() -> None:
    installed = Path(stock_engine.__file__).parent
    assert not installed.is_relative_to(SOURCE)
    assert version("stock-engine") == "1.0.0"
    for file in installed.glob("*.py"):
        assert file.read_bytes() == (SOURCE / "stock_engine" / file.name).read_bytes()


def test_a_changed_engine_is_never_packed(tmp_path: Path) -> None:
    (tmp_path / "engine" / "src").mkdir(parents=True)
    (tmp_path / "engine" / "src" / "play.py").write_text("changed")
    (tmp_path / "ENGINE_FINGERPRINT").write_text((APP.parent / "ENGINE_FINGERPRINT").read_text())
    with pytest.raises(CopyError, match="not the approved engine"):
        pack(tmp_path, tmp_path / "packages")
    assert not (tmp_path / "packages").exists()


def test_a_known_trade_gives_the_right_money() -> None:
    game = GameRound(("A",), ((1_000,), (1_250,), (1_100,)), 10_000)
    results = play_round(game, [[Order("A", "buy", 4)], [Order("A", "sell", 3)]])
    # 4 shares for $10.00, then $12.50 each. 3 are sold for $12.50, the last one ends at $11.00.
    assert [result.total for result in results] == [10_000, 11_000, 10_850]
