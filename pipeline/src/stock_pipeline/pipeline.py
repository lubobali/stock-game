"""The tables of the pipeline. Databricks runs this file; the real work is in the other files.

Every run reads the complete release again. A release never changes, so nothing can be read
twice or be left over from an older one.
"""

import sys

from pyspark import pipelines as dp
from pyspark.sql import DataFrame, SparkSession

spark = SparkSession.getActiveSession()
sys.path.append(spark.conf.get("stock_game.code"))

from stock_pipeline import checks as all_checks  # noqa: E402
from stock_pipeline import gold  # noqa: E402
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


@dp.materialized_view(comment="How many bad rows every check found. The gate reads this.")
def checks() -> DataFrame:
    return all_checks.checks(
        *(spark.read.table(n) for n in ("bronze", "silver", "levels", "level_prices")),
        level_clues=spark.read.table("level_clues"),
        stocks=_list("stocks", "stock STRING, name STRING"),
        trading_days=_list("trading_days", "date DATE"),
        level_count=LEVEL_COUNT,
    )
