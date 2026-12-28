"""The two gates: the stock data must be right before gold is built, and the levels before the game.

The result has only the names of the checks and how many rows are bad. It never shows a price.
"""

from functools import reduce

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as f

from stock_pipeline.gold import DAYS_BEFORE, DAYS_PLAYED
from stock_pipeline.silver import HIGHEST_PRICE, cents, stock

FITS = "every line fits the columns"
COMPLETE = "every stock has every trading day once"
PRICE = "price is between 1 cent and $10,000"
RANGE = "price is inside the range of the day"
VOLUME = "volume is over 0"
SPLITS = "splits are already in the prices"
LEVELS = "every level has 5 different stocks and the right dates"
SAME = "every level has the right price on every day"
CLUES = "clues are complete"
STOCK_CHECKS = (FITS, COMPLETE, PRICE, RANGE, VOLUME, SPLITS)
LEVEL_CHECKS = (LEVELS, SAME, CLUES)
CHECKS = STOCK_CHECKS + LEVEL_CHECKS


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
    text = f.when(f.col("Stock_Splits").rlike(r"^[0-9]+(\.[0-9]+)?$"), f.col("Stock_Splits"))
    rows = bronze.select(
        stock().alias("stock"),
        "Date",
        text.cast("double").alias("split"),
        cents("Close").alias("c"),
    ).withColumn("change", f.expr("ln(c / lag(c) OVER (PARTITION BY stock ORDER BY Date))"))
    return rows.where(
        "split IS NULL OR (split NOT IN (0, 1) AND abs(change + ln(split)) < abs(change))"
    )


def _expected_prices(
    silver: DataFrame, levels: DataFrame, trading_days: DataFrame, every_day: DataFrame
) -> DataFrame:
    """Every row that a level must have. The date of each day comes from the approved list."""
    numbers = trading_days.select("date", f.row_number().over(Window.orderBy("date")).alias("n"))
    first = numbers.select(f.col("date").alias("first_date"), f.col("n").alias("one"))
    return (
        levels.join(first, "first_date")
        .crossJoin(every_day)
        .join(numbers, f.expr("n = one + day - 1"))
        .join(silver, ["stock", "date"], "left")
        .select("level", "slot", "day", "date", "cents", "volume")
    )


def _wrong_levels(
    levels: DataFrame, stocks: DataFrame, trading_days: DataFrame, every_slot: DataFrame
) -> DataFrame:
    """The slots, the names, 5 different stocks, and the same 30 days for all of them."""
    order = Window.orderBy("date")
    lasts = trading_days.select(
        f.col("date").alias("first_date"),
        f.lead("date", DAYS_PLAYED - 1).over(order).alias("last_date"),
        f.lag("date", DAYS_BEFORE).over(order).isNotNull().alias("has_history"),
    )
    good = (
        levels.join(stocks, ["stock", "name"])
        .join(lasts.where("has_history"), ["first_date", "last_date"])
        .select("level", "slot")
    )
    mixed = levels.groupBy("level").agg(
        f.countDistinct("stock").alias("stocks"), f.countDistinct("first_date").alias("dates")
    )
    broken = mixed.where("stocks <> 5 OR dates <> 1")
    return _differences(good, every_slot).unionByName(
        broken.selectExpr("level", "CAST(NULL AS STRING) AS slot")
    )


def stock_checks(
    bronze: DataFrame, silver: DataFrame, stocks: DataFrame, trading_days: DataFrame
) -> DataFrame:
    """Gate 1, one row per check. `stocks` and `trading_days` are the approved lists."""
    ranges = bronze.select(
        cents("Low").alias("low"), cents("Close").alias("close"), cents("High").alias("high")
    )
    every_date = stocks.select("stock").crossJoin(trading_days.select("date"))
    results = [
        _bad(FITS, bronze.where("_rescued_data IS NOT NULL")),
        _bad(COMPLETE, _differences(silver.select("stock", "date"), every_date)),
        _bad(PRICE, _not_good(silver, f"cents BETWEEN 1 AND {HIGHEST_PRICE}")),
        _bad(RANGE, _not_good(ranges, "close BETWEEN low AND high")),
        _bad(VOLUME, _not_good(silver, "volume > 0")),
        _bad(SPLITS, _broken_splits(bronze)),
    ]
    return reduce(DataFrame.unionByName, results)


def level_checks(
    silver: DataFrame,
    levels: DataFrame,
    level_prices: DataFrame,
    level_clues: DataFrame,
    stocks: DataFrame,
    trading_days: DataFrame,
    level_count: int,
) -> DataFrame:
    """Gate 2, one row per check. `stocks` and `trading_days` are the approved lists."""
    spark = silver.sparkSession
    slots = spark.sql("SELECT explode(array('A', 'B', 'C', 'D', 'E')) AS slot")
    every_slot = spark.range(1, level_count + 1).selectExpr("int(id) AS level").crossJoin(slots)
    every_day = spark.range(-DAYS_BEFORE + 1, DAYS_PLAYED + 1).selectExpr("int(id) AS day")
    filled = " AND ".join(f"{column} IS NOT NULL" for column in level_clues.columns)
    keys = ["level", "slot", "day"]
    broken_clues = _not_good(level_clues, f"{filled} AND risk_word IN ('low', 'medium', 'high')")
    results = [
        _bad(LEVELS, _wrong_levels(levels, stocks, trading_days, every_slot)),
        _bad(
            SAME,
            _differences(level_prices, _expected_prices(silver, levels, trading_days, every_day)),
        ),
        _bad(
            CLUES,
            _differences(
                level_clues.select(keys), every_slot.crossJoin(every_day.where("day >= 1"))
            ).unionByName(broken_clues.select(keys)),
        ),
    ]
    return reduce(DataFrame.unionByName, results)
