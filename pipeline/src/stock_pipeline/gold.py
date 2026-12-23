"""Gold: the prices and the 4 clues of every level."""

from pyspark.sql import Column, DataFrame, Window
from pyspark.sql import functions as f

DAYS_BEFORE = 251
DAYS_PLAYED = 30


def level_prices(silver: DataFrame, levels: DataFrame) -> DataFrame:
    """Day 1 is the first played day, day 0 the day before, and day -250 the oldest."""
    numbered = silver.withColumn(
        "number", f.row_number().over(Window.partitionBy("stock").orderBy("date"))
    )
    first = numbered.select(
        "stock", f.col("date").alias("first_date"), f.col("number").alias("one")
    )
    return (
        levels.join(first, ["stock", "first_date"])
        .join(numbered, "stock")
        .withColumn("day", f.col("number") - f.col("one") + 1)
        .where(f.col("day").between(1 - DAYS_BEFORE, DAYS_PLAYED))
        .select("level", "slot", "day", "date", "cents", "volume")
    )


def _hundredths(above: Column, below: Column) -> Column:
    """100 x above / below, rounded to a whole number. Halves go away from zero."""
    exact = (above * 100).cast("decimal(38, 0)") / below.cast("decimal(20, 0)")
    return f.round(exact, 0)


def clues(prices: DataFrame) -> DataFrame:
    """The 4 clues for every day. The windows never look at a later day."""
    days = Window.partitionBy("level", "slot").orderBy("day")
    year = days.rowsBetween(-DAYS_BEFORE, 0)
    last_30, before_30 = days.rowsBetween(-29, 0), days.rowsBetween(-30, -1)
    today = f.col("cents").cast("long")
    week_ago, yesterday = f.lag("cents", 5).over(days), f.lag("cents", 1).over(days)
    before = f.sum("volume").over(before_30)
    change = (f.abs(today - yesterday) * 100).cast("decimal(18, 0)") / yesterday.cast(
        "decimal(10, 0)"
    )
    return (
        prices.withColumn("change", change)
        # The 30 changes together. A third has endless digits, so exact borders would be missed
        # by a tiny bit. Rounding to 6 digits brings them back.
        .withColumn("sum", f.round(f.sum("change").over(last_30), 6))
        .select(
            "level",
            "slot",
            "day",
            _hundredths((today - week_ago) * 100, week_ago).cast("int").alias("trend"),
            f.min("cents").over(year).alias("low"),
            f.max("cents").over(year).alias("high"),
            f.when(before > 0, _hundredths(f.col("volume") * 30, before))
            .cast("long")
            .alias("activity"),
            f.round(f.col("sum") * 100 / 30, 0).cast("int").alias("risk"),
            f.when(f.col("sum") < 30, "low")
            .when(f.col("sum") <= 75, "medium")
            .otherwise("high")
            .alias("risk_word"),
        )
    )


def level_clues(prices: DataFrame) -> DataFrame:
    return clues(prices).where(f.col("day") >= 1)
