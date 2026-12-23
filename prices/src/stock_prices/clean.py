"""Turn Yahoo's answers into whole cents. Stop if anything is wrong, and never fill in a price."""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from math import log

HIGHEST_PRICE = 1_000_000
# Longer numbers could be rounded twice. Yahoo's are at most 18 or 19 characters.
LONGEST_PRICE = 25
# A year on the US stock market has 250 to 253 trading days.
YEAR_DAYS = range(250, 254)


class BadPriceError(Exception):
    """The price data is wrong or not complete."""


@dataclass(frozen=True)
class Prices:
    """Checked prices. Every stock has one price and one volume for every day."""

    days: tuple[date, ...]
    cents: dict[str, tuple[int, ...]]
    volume: dict[str, tuple[int, ...]]


def to_cents(text: str) -> int:
    """The nearest whole cent. Half a cent goes up."""
    if not re.fullmatch(r"[0-9]+(\.[0-9]+)?(e-?[0-9]+)?", text) or len(text) > LONGEST_PRICE:
        raise BadPriceError(f"{text!r} is not a price")
    exact = Decimal(text) * 100
    if exact > HIGHEST_PRICE:
        raise BadPriceError(f"{text} is over the highest price")
    cents = int(exact.quantize(Decimal(1), ROUND_HALF_UP))
    if cents < 1:
        raise BadPriceError(f"{text} is less than one cent")
    return cents


def clean(files: Mapping[str, Sequence[Mapping[str, str]]]) -> Prices:
    """Check every stock and put them on the same trading days."""
    if not files:
        raise BadPriceError("there are no stocks")
    dates = {
        stock: [date.fromisoformat(row["Date"]) for row in rows] for stock, rows in files.items()
    }
    days = sorted(set().union(*dates.values()))
    cents, volume = {}, {}
    for stock, rows in files.items():
        _check_days(stock, dates[stock], days)
        cents[stock] = tuple(_price(stock, row) for row in rows)
        volume[stock] = tuple(_volume(stock, row) for row in rows)
        _check_splits(stock, rows, cents[stock])
    return Prices(tuple(days), cents, volume)


def check_full_years(days: Sequence[date], first: date, last: date) -> None:
    """A day that is missing for every stock shows up as a year that is too short."""
    count = Counter(day.year for day in days)
    for year in range(first.year, last.year + 1):
        full = first <= date(year, 1, 1) and date(year, 12, 31) <= last
        if full and count[year] not in YEAR_DAYS:
            raise BadPriceError(f"{year} has {count[year]} trading days")


def _check_days(stock: str, own: list[date], days: list[date]) -> None:
    missing = sorted(set(days) - set(own))
    if missing:
        raise BadPriceError(f"{stock} has no price on {missing[0]}")
    if own != days:
        raise BadPriceError(f"{stock} has a day twice or in the wrong order")


def _price(stock: str, row: Mapping[str, str]) -> int:
    try:
        cents = to_cents(row["Close"])
        if not to_cents(row["Low"]) <= cents <= to_cents(row["High"]):
            raise BadPriceError("the close is outside the range of the day")
    except BadPriceError as problem:
        raise BadPriceError(f"{stock} on {row['Date']}: {problem}") from None
    return cents


def _volume(stock: str, row: Mapping[str, str]) -> int:
    # yfinance writes 0 if the volume is missing, and these stocks trade every day.
    if not re.fullmatch(r"0*[1-9][0-9]*", row["Volume"]):
        raise BadPriceError(f"{stock} on {row['Date']}: {row['Volume']!r} is not a volume")
    return int(row["Volume"])


def _check_splits(stock: str, rows: Sequence[Mapping[str, str]], cents: Sequence[int]) -> None:
    """A 10-for-1 split must not look like a 90% loss."""
    for before, after, row in zip(cents, cents[1:], rows[1:], strict=False):
        if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", row["Stock Splits"]):
            raise BadPriceError(f"{stock} on {row['Date']}: the split is not a number")
        split = float(row["Stock Splits"])
        if split in (0.0, 1.0):
            continue
        change = log(after / before)
        if abs(change + log(split)) < abs(change):
            raise BadPriceError(f"{stock} on {row['Date']}: the split is not in the old prices")
