"""A made-up stock market: 6 stocks, 300 trading days and 2 levels."""

import csv
import random
from dataclasses import dataclass, field
from pathlib import Path

import exchange_calendars
from pyspark.sql import DataFrame, SparkSession
from stock_engine.best import BestPlay
from stock_prices.clean import Prices, clean
from stock_prices.rounds import Pick
from stock_prices.tables import Table, answer_key, levels, write
from stock_prices.totals import perfect_total, to_round

from stock_pipeline.publish import TABLES
from stock_pipeline.silver import COLUMNS, SAVED_COLUMNS

STOCKS = ("AAA", "BBB", "CCC", "DDD", "EEE", "FFF")
NEW_YORK = exchange_calendars.get_calendar("XNYS", start="2017-01-03", end="2018-12-31")
DAYS = [day.date() for day in NEW_YORK.sessions][:300]
PICKS = [
    Pick(1, ("BBB", "CCC", "AAA", "DDD", "EEE"), 251),
    Pick(2, ("FFF", "AAA", "EEE", "BBB", "CCC"), 270),
]

Row = dict[str, str | None]


def _files() -> dict[str, list[Row]]:
    dice = random.Random(1)
    files: dict[str, list[Row]] = {}
    for number, stock in enumerate(STOCKS):
        price = 20.0 * (number + 1)
        files[stock] = []
        for day in DAYS:
            price = max(1.0, price * (1 + dice.uniform(-0.04, 0.04)))
            close = repr(price)
            files[stock].append(
                {
                    "Date": day.isoformat(),
                    "Open": close,
                    "High": repr(price * 1.01),
                    "Low": repr(price * 0.99),
                    "Close": close,
                    "Adj Close": "1.0",
                    "Volume": str(dice.randrange(1_000, 9_000_000)),
                    "Dividends": "0.0",
                    "Stock Splits": "0.0",
                }
            )
    return files


@dataclass
class Market:
    """Change `files` first, then ask for the tables."""

    spark: SparkSession
    files: dict[str, list[Row]] = field(default_factory=_files)
    picks: list[Pick] = field(default_factory=lambda: PICKS)

    def bronze(self) -> DataFrame:
        rows = [
            (*(row[name] for name in COLUMNS), None, f"{stock}.csv")
            for stock, lines in self.files.items()
            for row in lines
        ]
        columns = ", ".join(
            f"`{name}` string" for name in (*SAVED_COLUMNS, "_rescued_data", "file")
        )
        return self.spark.createDataFrame(rows, columns)

    def write(self, folder: Path) -> None:
        """The same as files, like a release."""
        (folder / "prices").mkdir(parents=True, exist_ok=True)
        for stock, lines in self.files.items():
            with (folder / "prices" / f"{stock}.csv").open("w", newline="") as file:
                out = csv.DictWriter(file, COLUMNS)
                out.writeheader()
                out.writerows(lines)
        names = {stock: stock.title() for stock in STOCKS}
        write(folder / "levels.csv", levels(self.picks, names, DAYS))
        write(folder / "stocks.csv", Table(("stock", "name"), list(names.items())))
        write(folder / "trading_days.csv", Table(("date",), [(day,) for day in DAYS]))

    def levels(self) -> DataFrame:
        table = levels(self.picks, {stock: stock.title() for stock in STOCKS}, DAYS)
        return self.spark.createDataFrame(
            table.rows,
            "level int, slot string, stock string, name string, first_date date, last_date date",
        )

    def answer_key(self, engine: str) -> dict[str, list[tuple]]:
        """Every table for the game, calculated by the other program."""
        prices, names = self.key(), {stock: stock.title() for stock in STOCKS}
        games = [to_round(prices, pick) for pick in self.picks]
        best = [perfect_total(game) for game in games]
        assert all(isinstance(answer, BestPlay) for answer in best)
        key = answer_key(self.picks, prices, names, engine, games, best)
        return {name: key[name].rows for name in TABLES}

    def history(self) -> list[tuple]:
        """Every price of every stock, also from the days before the first level."""
        prices = self.key()
        return [
            (stock, str(day), prices.cents[stock][n], prices.volume[stock][n])
            for stock in STOCKS
            for n, day in enumerate(prices.days)
        ]

    def key(self) -> Prices:
        """The same prices, cleaned by the other program."""
        return clean({stock: self.files[stock] for stock in STOCKS})
