"""The tables of the pipeline. Databricks runs this file; the real work is in the other files.

Every run reads the complete release again. A release never changes, so nothing can be read
twice or be left over from an older one.
"""

import sys

from pyspark import pipelines as dp
from pyspark.sql import DataFrame, SparkSession

spark = SparkSession.getActiveSession()
sys.path.append(spark.conf.get("stock_game.code"))

from stock_pipeline import checks, gold  # noqa: E402
from stock_pipeline import silver as cleaning  # noqa: E402

RELEASE = spark.conf.get("stock_game.release")
LEVEL_COUNT = int(spark.conf.get("stock_game.level_count"))


def _list(name: str, columns: str) -> DataFrame:
    return spark.read.csv(f"{RELEASE}/{name}.csv", schema=columns, header=True, mode="FAILFAST")


@dp.materialized_view(comment="Every line of the price files, unchanged, as text.")
def bronze() -> DataFrame:
    return cleaning.bronze(spark, f"{RELEASE}/prices")


@dp.materialized_view(comment="Whole cents and real dates. Wrong text is empty.")
def silver() -> DataFrame:
    return cleaning.silver(spark.read.table("bronze"))


def _stocks() -> DataFrame:
    return _list("stocks", "stock STRING, name STRING")


def _trading_days() -> DataFrame:
    return _list("trading_days", "date DATE")


@dp.materialized_view(comment="How many bad rows every check of the stock data found.")
def stock_checks() -> DataFrame:
    return checks.stock_checks(
        spark.read.table("bronze"), spark.read.table("silver"), _stocks(), _trading_days()
    )


@dp.materialized_view(comment="Gate 1. One bad row stops the run before gold is built.")
@dp.expect_or_fail("the stock data is good", "bad = 0")
def stock_gate() -> DataFrame:
    return spark.read.table("stock_checks")


@dp.materialized_view(comment="The 5 stocks of every level, in the fixed order.")
def levels() -> DataFrame:
    columns = "level INT, slot STRING, stock STRING, name STRING, first_date DATE, last_date DATE"
    return _list("levels", columns).where(f"level <= {LEVEL_COUNT}")


@dp.materialized_view(comment="Day 1 is the first played day. The days before are history.")
def level_prices() -> DataFrame:
    return gold.level_prices(spark.read.table("silver"), spark.read.table("levels"))


@dp.materialized_view(comment="The 4 clues of every played day. They never know the future.")
def level_clues() -> DataFrame:
    return gold.level_clues(spark.read.table("level_prices"))


@dp.materialized_view(comment="How many bad rows every check of the levels found.")
def level_checks() -> DataFrame:
    return checks.level_checks(
        *(spark.read.table(n) for n in ("silver", "levels", "level_prices", "level_clues")),
        stocks=_stocks(),
        trading_days=_trading_days(),
        level_count=LEVEL_COUNT,
    )


@dp.materialized_view(comment="Gate 2. One bad row stops the run before the game gets anything.")
@dp.expect_or_fail("the levels are good", "bad = 0")
def level_gate() -> DataFrame:
    return spark.read.table("level_checks")
