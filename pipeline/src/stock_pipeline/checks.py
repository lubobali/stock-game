"""Every check that must pass before the game may see new data.

The result has only the names of the checks and how many rows are bad. It never shows a price.
"""

from functools import reduce

from pyspark.sql import DataFrame
from pyspark.sql import functions as f

from stock_pipeline.gold import DAYS_BEFORE, DAYS_PLAYED
from stock_pipeline.silver import cents, stock

FITS = "every line fits the columns"
COMPLETE = "every stock has every trading day once"
PRICE = "price is between 1 cent and $10,000"
RANGE = "price is inside the range of the day"
VOLUME = "volume is over 0"
SPLITS = "splits are already in the prices"
LEVELS = "levels are complete"
SAME = "level prices are the clean prices"
CLUES = "clues are complete"
CHECKS = (FITS, COMPLETE, PRICE, RANGE, VOLUME, SPLITS, LEVELS, SAME, CLUES)

HIGHEST_PRICE = 1_000_000


def _bad(name: str, rows: DataFrame) -> DataFrame:
    return rows.agg(f.count("*").alias("bad")).select(f.lit(name).alias("name"), "bad")


def _not_good(rows: DataFrame, good: str) -> DataFrame:
    """Rows that are not clearly good. An empty value is never good."""
    return rows.where(~f.coalesce(f.expr(good), f.lit(False)))


def _differences(one: DataFrame, two: DataFrame) -> DataFrame:
    """Rows that are only in one of the two. A row that is there twice counts too."""
    return one.exceptAll(two).unionByName(two.exceptAll(one))


def _broken_splits(bronze: DataFrame) -> DataFrame:
    """A 10-for-1 split must not look like a 90% loss."""
    text = f.when(f.col("Stock Splits").rlike(r"^[0-9]+(\.[0-9]+)?$"), f.col("Stock Splits"))
    rows = bronze.select(
        stock().alias("stock"),
        "Date",
        text.cast("double").alias("split"),
        cents("Close").alias("c"),
    ).withColumn("change", f.expr("ln(c / lag(c) OVER (PARTITION BY stock ORDER BY Date))"))
    return rows.where(
        "split IS NULL OR (split NOT IN (0, 1) AND abs(change + ln(split)) < abs(change))"
    )


def checks(
    bronze: DataFrame,
    silver: DataFrame,
    levels: DataFrame,
    level_prices: DataFrame,
    level_clues: DataFrame,
    stocks: DataFrame,
    trading_days: DataFrame,
    level_count: int,
) -> DataFrame:
    """One row per check. `stocks` and `trading_days` are the approved lists."""
    spark = bronze.sparkSession
    slots = spark.sql("SELECT explode(array('A', 'B', 'C', 'D', 'E')) AS slot")
    every_slot = spark.range(1, level_count + 1).selectExpr("int(id) AS level").crossJoin(slots)
    every_day = spark.range(-DAYS_BEFORE + 1, DAYS_PLAYED + 1).selectExpr("int(id) AS day")
    ranges = bronze.select(
        cents("Low").alias("low"), cents("Close").alias("close"), cents("High").alias("high")
    )
    clean = level_prices.join(levels, ["level", "slot"], "left").select(
        "stock", "date", level_prices["cents"], level_prices["volume"]
    )
    filled = level_clues.dropna(subset=[c for c in level_clues.columns if c != "activity"])
    results = [
        _bad(FITS, bronze.where("_rescued_data IS NOT NULL")),
        _bad(
            COMPLETE,
            _differences(
                silver.select("stock", "date"),
                stocks.select("stock").crossJoin(trading_days.select("date")),
            ),
        ),
        _bad(PRICE, _not_good(silver, f"cents BETWEEN 1 AND {HIGHEST_PRICE}")),
        _bad(RANGE, _not_good(ranges, "close BETWEEN low AND high")),
        _bad(VOLUME, _not_good(silver, "volume > 0")),
        _bad(SPLITS, _broken_splits(bronze)),
        _bad(
            LEVELS,
            _differences(
                level_prices.select("level", "slot", "day"), every_slot.crossJoin(every_day)
            ),
        ),
        _bad(SAME, clean.distinct().exceptAll(silver.distinct())),
        _bad(
            CLUES,
            _differences(
                filled.select("level", "slot", "day"),
                every_slot.crossJoin(every_day.where("day >= 1")),
            ),
        ),
    ]
    return reduce(DataFrame.unionByName, results)
