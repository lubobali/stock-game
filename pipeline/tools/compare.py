"""Run the pipeline's own code on the real files on this computer and compare it with the key.

compare.py RELEASE_FOLDER KEY_FOLDER    It prints only counts, never a price.
"""

import sys
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as f

from stock_pipeline.checks import checks
from stock_pipeline.gold import level_clues, level_prices
from stock_pipeline.silver import COLUMNS, silver

LEVELS = "level int, slot string, stock string, name string, first_date date, last_date date"


def differences(found: DataFrame, key: DataFrame) -> int:
    """Rows that are only in one of the two tables."""
    return found.exceptAll(key).count() + key.exceptAll(found).count()


def main(release: str, key: str) -> None:
    spark = (
        SparkSession.builder.master("local[4]")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "8")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    text = ", ".join(f"`{name}` string" for name in COLUMNS)
    bronze = spark.read.csv(f"{release}/prices", schema=text, header=True, enforceSchema=False)
    bronze = bronze.withColumn("_rescued_data", f.lit(None).cast("string"))
    bronze = bronze.withColumn("file", f.input_file_name())
    levels = spark.read.csv(f"{release}/levels.csv", schema=LEVELS, header=True)
    clean = silver(bronze).cache()
    prices = level_prices(clean, levels).cache()
    tables = {"silver": clean, "level_prices": prices, "level_clues": level_clues(prices)}
    wrong = 0
    for name, found in tables.items():
        same = spark.read.csv(str(Path(key) / f"{name}.csv"), schema=found.schema, header=True)
        different = differences(found, same)
        wrong += different
        print(f"{name}: {found.count()} rows, {different} different")
    stocks = spark.read.csv(
        f"{release}/stocks.csv", schema="stock string, name string", header=True
    )
    days = spark.read.csv(f"{release}/trading_days.csv", schema="date date", header=True)
    result = checks(bronze, clean, levels, prices, tables["level_clues"], stocks, days, 100)
    for name, bad in result.collect():
        wrong += bad
        print(f"{name}: {bad} bad")
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main(*sys.argv[1:])
