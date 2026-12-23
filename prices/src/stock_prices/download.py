"""Get the daily prices from Yahoo once and keep the original answer on this computer."""

import csv
import time
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path

import yfinance as yf

PAUSE_SECONDS = 1.0


class DownloadError(Exception):
    """Yahoo gave no prices. We stop, and never try to get around a block."""


def download_all(symbols: Iterable[str], first: date, last: date, folder: Path) -> None:
    """Save one file per stock. A stock that already has a file is skipped."""
    folder.mkdir(parents=True, exist_ok=True)
    for symbol in symbols:
        file = folder / f"{symbol}.csv"
        if file.exists():
            continue
        # Without auto_adjust=False, yfinance also changes old prices for dividends.
        answer = yf.Ticker(symbol).history(
            start=first.isoformat(),
            end=(last + timedelta(days=1)).isoformat(),
            auto_adjust=False,
            back_adjust=False,
            repair=False,
            keepna=True,
            actions=True,
        )
        if answer.empty:
            raise DownloadError(f"Yahoo gave no prices for {symbol}")
        answer.index = answer.index.strftime("%Y-%m-%d")
        # A half-written file never gets the real name.
        unfinished = file.with_suffix(".part")
        answer.to_csv(unfinished, index_label="Date")
        unfinished.replace(file)
        time.sleep(PAUSE_SECONDS)


def read_file(file: Path) -> list[dict[str, str]]:
    with file.open(encoding="utf-8", newline="") as lines:
        return list(csv.DictReader(lines))
