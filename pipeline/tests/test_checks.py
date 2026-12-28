from collections.abc import Callable

import pytest
from market import DAYS, STOCKS, Market
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import expr, lit

from stock_pipeline.checks import (
    CHECKS,
    LEVEL_CHECKS,
    STOCK_CHECKS,
    level_checks,
    stock_checks,
)
from stock_pipeline.gold import level_clues, level_prices
from stock_pipeline.silver import silver

RIGHT_PRICES = "every level has the right price on every day"


def problems(
    market: Market,
    change: Callable[[DataFrame], DataFrame] = lambda table: table,
    change_levels: Callable[[DataFrame], DataFrame] = lambda table: table,
    change_clues: Callable[[DataFrame], DataFrame] = lambda table: table,
) -> set[str]:
    """The names of the checks that failed. The changes damage finished tables."""
    bronze, levels = market.bronze(), change_levels(market.levels())
    clean = silver(bronze)
    prices = change(level_prices(clean, levels))
    stocks = market.spark.createDataFrame(
        [(stock, stock.title()) for stock in STOCKS], "stock string, name string"
    )
    days = market.spark.createDataFrame([(day,) for day in DAYS], "date date")
    clues = change_clues(level_clues(prices))
    first = stock_checks(bronze, clean, stocks, days)
    second = level_checks(clean, levels, prices, clues, stocks, days, 2)
    found = set()
    for result, names in ((first, STOCK_CHECKS), (second, LEVEL_CHECKS)):
        assert result.columns == ["name", "bad"]
        rows = result.collect()
        assert sorted(row["name"] for row in rows) == sorted(names)
        found |= {row["name"] for row in rows if row["bad"] != 0}
    return found


def test_every_check_is_in_one_gate() -> None:
    """6 look at the stock data before gold is built, and 3 at the levels."""
    assert (len(STOCK_CHECKS), len(LEVEL_CHECKS)) == (6, 3)
    assert STOCK_CHECKS + LEVEL_CHECKS == CHECKS
    assert len(set(CHECKS)) == 9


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
    assert found_by in STOCK_CHECKS


def test_a_line_that_does_not_fit_the_columns_is_found(spark: SparkSession) -> None:
    market = Market(spark)
    bronze = market.bronze()
    market.bronze = lambda: bronze.selectExpr(  # type: ignore[method-assign]
        "Date",
        "Open",
        "High",
        "Low",
        "Close",
        "Adj_Close",
        "Volume",
        "Dividends",
        "Stock_Splits",
        "IF(file = 'CCC.csv', '{}', NULL) AS _rescued_data",
        "file",
    )
    assert problems(market) == {"every line fits the columns"}


@pytest.mark.parametrize(
    ("change", "found_by"),
    [
        (
            lambda table: table.where("NOT (level = 2 AND slot = 'B' AND day = 7)"),
            RIGHT_PRICES,
        ),
        (lambda table: table.where("level = 1"), RIGHT_PRICES),
        (
            lambda table: table.unionByName(table.where("day = 30")),
            RIGHT_PRICES,
        ),
        (
            lambda table: table.selectExpr(
                "level",
                "CASE slot WHEN 'A' THEN 'B' WHEN 'B' THEN 'A' ELSE slot END AS slot",
                "day",
                "date",
                "cents",
                "volume",
            ),
            RIGHT_PRICES,
        ),
    ],
)
def test_damaged_levels_are_found(
    spark: SparkSession, change: Callable[[DataFrame], DataFrame], found_by: str
) -> None:
    assert found_by in problems(Market(spark), change)


def day_from(day: int, other: int) -> Callable[[DataFrame], DataFrame]:
    """The date, price and volume of `day` become those of the `other` day."""

    def change(table: DataFrame) -> DataFrame:
        moved = table.where(f"day = {other}").withColumn("day", lit(day))
        return table.where(f"day <> {day}").unionByName(moved)

    return change


def test_tomorrows_price_on_today_is_found(spark: SparkSession) -> None:
    found = problems(Market(spark), day_from(1, 2))
    assert RIGHT_PRICES in found


def test_two_days_that_changed_places_are_found(spark: SparkSession) -> None:
    swap = "CASE day WHEN 3 THEN 4 WHEN 4 THEN 3 ELSE day END"
    found = problems(Market(spark), lambda table: table.withColumn("day", expr(swap)))
    assert RIGHT_PRICES in found


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("stock", "IF(slot = 'B', 'BBB', stock)"),  # BBB is slot A of level 1 already.
        ("stock", "IF(slot = 'B', 'XXX', stock)"),
        ("name", "IF(slot = 'B', 'Other', name)"),
        ("first_date", "IF(slot = 'B', date_add(first_date, 1), first_date)"),
        ("first_date", "DATE'2017-01-07'"),
        ("last_date", "date_add(last_date, 1)"),
        ("slot", "IF(slot = 'B', 'A', slot)"),
        ("level", "IF(level = 2, 3, level)"),
    ],
)
def test_a_wrong_list_of_levels_is_found(spark: SparkSession, column: str, value: str) -> None:
    def change(table: DataFrame) -> DataFrame:
        return table.withColumn(column, expr(value))

    found = problems(Market(spark), change_levels=change)
    assert "every level has 5 different stocks and the right dates" in found


@pytest.mark.parametrize(
    "values",
    [
        # Everything about the stock is right, but level 1 has it already in slot A.
        {"stock": "'BBB'", "name": "'Bbb'"},
        # 30 real trading days, but one day later than the other stocks of the level.
        {"first_date": f"DATE'{DAYS[252]}'", "last_date": f"DATE'{DAYS[281]}'"},
    ],
)
def test_stocks_that_do_not_fit_together_are_found(
    spark: SparkSession, values: dict[str, str]
) -> None:
    def change(table: DataFrame) -> DataFrame:
        here = "level = 1 AND slot = 'B'"
        return table.withColumns({c: expr(f"IF({here}, {v}, {c})") for c, v in values.items()})

    market = Market(spark)
    prices = level_prices(silver(market.bronze()), change(market.levels()))
    found = problems(market, lambda _: prices, change_levels=change)
    assert found == {"every level has 5 different stocks and the right dates"}


@pytest.mark.parametrize(
    ("column", "value"),
    [("activity", "NULL"), ("risk_word", "'huge'"), ("trend", "NULL"), ("day", "31")],
)
def test_a_clue_that_is_missing_or_impossible_is_found(
    spark: SparkSession, column: str, value: str
) -> None:
    where = "level = 2 AND slot = 'B' AND day = 7"

    def change(table: DataFrame) -> DataFrame:
        return table.withColumn(column, expr(f"IF({where}, {value}, {column})"))

    assert problems(Market(spark), change_clues=change) == {"clues are complete"}


def test_a_second_broken_clue_is_found(spark: SparkSession) -> None:
    def change(table: DataFrame) -> DataFrame:
        one = table.where("level = 2 AND slot = 'B' AND day = 7")
        return table.unionByName(one.withColumn("risk_word", lit("huge")))

    assert problems(Market(spark), change_clues=change) == {"clues are complete"}
