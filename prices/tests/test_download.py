"""Only Yahoo is replaced by a fake. Everything else is our real code."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from stock_prices import download
from stock_prices.download import DownloadError, download_all, read_file

FIRST, LAST = date(2024, 6, 6), date(2024, 6, 10)


def answer() -> pd.DataFrame:
    days = pd.DatetimeIndex(["2024-06-06", "2024-06-07", "2024-06-10"], tz="America/New_York")
    return pd.DataFrame(
        {
            "Close": [120.998, float("nan"), 121.79],
            "Adj Close": [119.0, 118.0, 120.0],
            "Volume": [100, 200, 300],
            "Dividends": [0.0, 0.0, 0.0],
            "Stock Splits": [0.0, 0.0, 10.0],
        },
        index=days,
    )


class FakeYahoo:
    def __init__(self, broken: str = "") -> None:
        self.asked: list[str] = []
        self.options: list[dict[str, object]] = []
        self.broken = broken

    def Ticker(self, symbol: str) -> "FakeYahoo":
        self.asked.append(symbol)
        return self

    def history(self, **options: object) -> pd.DataFrame:
        self.options.append(options)
        return pd.DataFrame() if self.asked[-1] == self.broken else answer()


@pytest.fixture
def yahoo(monkeypatch: pytest.MonkeyPatch) -> FakeYahoo:
    fake = FakeYahoo()
    monkeypatch.setattr(download.yf, "Ticker", fake.Ticker)
    monkeypatch.setattr(download, "PAUSE_SECONDS", 0)
    return fake


def test_it_asks_for_split_adjusted_prices_and_includes_the_last_day(
    yahoo: FakeYahoo, tmp_path: Path
) -> None:
    download_all(["NVDA"], FIRST, LAST, tmp_path)
    options = yahoo.options[0]
    assert options["auto_adjust"] is False
    assert options["back_adjust"] is False
    assert options["repair"] is False
    assert options["keepna"] is True
    assert options["actions"] is True
    assert (options["start"], options["end"]) == ("2024-06-06", "2024-06-11")


def test_the_original_answer_is_kept_exactly(yahoo: FakeYahoo, tmp_path: Path) -> None:
    download_all(["NVDA"], FIRST, LAST, tmp_path)
    rows = read_file(tmp_path / "NVDA.csv")
    assert [row["Date"] for row in rows] == ["2024-06-06", "2024-06-07", "2024-06-10"]
    assert [row["Close"] for row in rows] == ["120.998", "", "121.79"]
    assert [row["Adj Close"] for row in rows] == ["119.0", "118.0", "120.0"]
    assert rows[2]["Stock Splits"] == "10.0"


def test_a_finished_stock_is_not_downloaded_again(yahoo: FakeYahoo, tmp_path: Path) -> None:
    download_all(["NVDA"], FIRST, LAST, tmp_path)
    download_all(["NVDA", "KO"], FIRST, LAST, tmp_path)
    assert yahoo.asked == ["NVDA", "KO"]


def test_an_empty_answer_stops_and_saves_nothing(yahoo: FakeYahoo, tmp_path: Path) -> None:
    yahoo.broken = "KO"
    with pytest.raises(DownloadError, match="KO"):
        download_all(["NVDA", "KO", "F"], FIRST, LAST, tmp_path)
    assert yahoo.asked == ["NVDA", "KO"]
    assert [file.name for file in tmp_path.iterdir()] == ["NVDA.csv"]
