from collections.abc import Callable

import pytest
from market import DAYS, STOCKS, Market
from pyspark.sql import DataFrame, SparkSession

from stock_pipeline.checks import CHECKS, checks
from stock_pipeline.gold import level_clues, level_prices
from stock_pipeline.silver import silver


def problems(
    market: Market, change: Callable[[DataFrame], DataFrame] = lambda table: table
) -> set[str]:
    """The names of the checks that failed. `change` damages the finished level prices."""
    bronze, levels = market.bronze(), market.levels()
    clean = silver(bronze)
    prices = change(level_prices(clean, levels))
    stocks = market.spark.createDataFrame([(stock,) for stock in STOCKS], "stock string")
    days = market.spark.createDataFrame([(day,) for day in DAYS], "date date")
    result = checks(bronze, clean, levels, prices, level_clues(prices), stocks, days, 2)
    assert result.columns == ["name", "bad"]
    rows = result.collect()
    assert sorted(row["name"] for row in rows) == sorted(CHECKS)
    return {row["name"] for row in rows if row["bad"] != 0}


def test_good_data_has_no_problems(spark: SparkSession) -> None:
    assert problems(Market(spark)) == set()


def set_field(name: str, value: str | None) -> Callable[[Market], None]:
    return lambda market: market.files["CCC"][100].update({name: value})


def double_day(market: Market) -> None:
    market.files["CCC"].append(dict(market.files["CCC"][100]))


def missing_row_hidden_by_a_double_one(market: Market) -> None:
    market.files["CCC"][100] = dict(market.files["CCC"][101])


def split_that_looks_like_a_loss(market: Market) -> None:
    for row in market.files["CCC"][:100]:
        row.update({name: repr(float(row[name] or 0) * 10) for name in ("High", "Low", "Close")})
    market.files["CCC"][100]["Stock Splits"] = "10.0"


def weekend_in_every_file(market: Market) -> None:
    # 2017-01-06 was a Friday.
    for rows in market.files.values():
        assert rows[3]["Date"] == "2017-01-06"
        rows[3]["Date"] = "2017-01-07"


def file_of_an_unknown_stock(market: Market) -> None:
    market.files["XXX"] = [dict(row) for row in market.files["CCC"]]


def empty_table(market: Market) -> None:
    market.files = {"AAA": []}


@pytest.mark.parametrize(
    ("damage", "found_by"),
    [
        (set_field("Close", "0.0"), "price is between 1 cent and $10,000"),
        (set_field("Close", "0.004"), "price is between 1 cent and $10,000"),
        (set_field("Close", "10000.01"), "price is between 1 cent and $10,000"),
        (set_field("Close", ""), "price is between 1 cent and $10,000"),
        (set_field("Close", "-5.0"), "price is between 1 cent and $10,000"),
        (set_field("Low", "9999.0"), "price is inside the range of the day"),
        (set_field("High", None), "price is inside the range of the day"),
        (set_field("Volume", "0"), "volume is over 0"),
        (set_field("Volume", "-5"), "volume is over 0"),
        (set_field("Volume", "1.5"), "volume is over 0"),
        (set_field("Stock Splits", "x"), "splits are already in the prices"),
        (split_that_looks_like_a_loss, "splits are already in the prices"),
        (set_field("Date", "2017-13-01"), "every stock has every trading day once"),
        (lambda market: market.files["CCC"].pop(100), "every stock has every trading day once"),
        (double_day, "every stock has every trading day once"),
        (missing_row_hidden_by_a_double_one, "every stock has every trading day once"),
        (weekend_in_every_file, "every stock has every trading day once"),
        (lambda market: market.files.pop("FFF"), "every stock has every trading day once"),
        (file_of_an_unknown_stock, "every stock has every trading day once"),
        (empty_table, "every stock has every trading day once"),
    ],
)
def test_every_planted_mistake_is_found(
    spark: SparkSession, damage: Callable[[Market], object], found_by: str
) -> None:
    market = Market(spark)
    damage(market)
    assert found_by in problems(market)


def test_a_line_that_does_not_fit_the_columns_is_found(spark: SparkSession) -> None:
    market = Market(spark)
    bronze = market.bronze()
    market.bronze = lambda: bronze.selectExpr(  # type: ignore[method-assign]
        "Date",
        "Open",
        "High",
        "Low",
        "Close",
        "`Adj Close`",
        "Volume",
        "Dividends",
        "`Stock Splits`",
        "IF(file = 'CCC.csv', '{}', NULL) AS _rescued_data",
        "file",
    )
    assert problems(market) == {"every line fits the columns"}


@pytest.mark.parametrize(
    ("change", "found_by"),
    [
        (
            lambda table: table.where("NOT (level = 2 AND slot = 'B' AND day = 7)"),
            "levels are complete",
        ),
        (lambda table: table.where("level = 1"), "levels are complete"),
        (lambda table: table.unionByName(table.where("day = 30")), "levels are complete"),
        (
            lambda table: table.selectExpr(
                "level",
                "CASE slot WHEN 'A' THEN 'B' WHEN 'B' THEN 'A' ELSE slot END AS slot",
                "day",
                "date",
                "cents",
                "volume",
            ),
            "level prices are the clean prices",
        ),
    ],
)
def test_damaged_levels_are_found(
    spark: SparkSession, change: Callable[[DataFrame], DataFrame], found_by: str
) -> None:
    assert found_by in problems(Market(spark), change)
