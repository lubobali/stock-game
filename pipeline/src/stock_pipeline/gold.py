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


# Every daily change is saved as a whole number of these parts of a percent. The error of 30
# changes together is far below one part, so rounding to whole parts gives an exact border back.
PARTS = 10**20


def _round_half_away(above: str, below: str) -> Column:
    """above / below, rounded to a whole number, only with whole numbers. below is over 0."""
    size = f"(2 * abs({above}) + {below}) div (2 * {below})"
    return f.expr(f"CASE WHEN {above} < 0 THEN -({size}) ELSE {size} END")


def clues(prices: DataFrame) -> DataFrame:
    """The 4 clues for every day. The windows never look at a later day."""
    days = Window.partitionBy("level", "slot").orderBy("day")
    year = days.rowsBetween(-DAYS_BEFORE, 0)
    last_30, before_30 = days.rowsBetween(-29, 0), days.rowsBetween(-30, -1)
    change = f"""
        CAST(CAST(abs(today - yesterday) * 100 AS DECIMAL(38, 0)) * {PARTS} AS DECIMAL(38, 0))
        / CAST(yesterday AS DECIMAL(10, 0))
    """
    return (
        prices.withColumn("today", f.col("cents").cast("long"))
        .withColumn("yesterday", f.lag("today", 1).over(days))
        .withColumn("week_ago", f.lag("today", 5).over(days))
        .withColumn("before", f.sum("volume").over(before_30))
        .withColumn("change", f.expr(change))
        .withColumn("sum", f.round(f.sum("change").over(last_30), 0).cast("decimal(38, 0)"))
        .select(
            "level",
            "slot",
            "day",
            _round_half_away("(10000 * (today - week_ago))", "week_ago").alias("trend"),
            f.min("cents").over(year).alias("low"),
            f.max("cents").over(year).alias("high"),
            f.when(f.col("before") > 0, _round_half_away("(volume * 3000)", "before")).alias(
                "activity"
            ),
            _round_half_away("(sum * 100)", f"(30 * {PARTS})").alias("risk"),
            f.when(f.expr(f"sum < 30 * {PARTS}"), "low")
            .when(f.expr(f"sum <= 75 * {PARTS}"), "medium")
            .otherwise("high")
            .alias("risk_word"),
        )
    )


def level_clues(prices: DataFrame) -> DataFrame:
    return clues(prices).where(f.col("day") >= 1)
