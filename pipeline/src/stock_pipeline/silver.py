"""Bronze: every line as it is. Silver: one row per stock and trading day, in whole cents."""

from pyspark.sql import Column, DataFrame, SparkSession
from pyspark.sql import functions as f

# Exactly the columns of a price file, in this order. Bronze keeps them all as text.
COLUMNS = (
    "Date",
    "Open",
    "High",
    "Low",
    "Close",
    "Adj Close",
    "Volume",
    "Dividends",
    "Stock Splits",
)
NUMBER = r"^[0-9]+(\.[0-9]+)?(e-?[0-9]+)?$"


def bronze(spark: SparkSession, folder: str) -> DataFrame:
    """Every line unchanged, as text. A line that doesn't fit is kept in `_rescued_data`.

    It stops if the first line of a file has other column names.
    """
    columns = ", ".join(f"`{name}` STRING" for name in (*COLUMNS, "_rescued_data"))
    lines = spark.read.csv(
        folder,
        schema=columns,
        header=True,
        enforceSchema=False,
        columnNameOfCorruptRecord="_rescued_data",
    )
    return lines.selectExpr("*", "_metadata.file_name AS file")


def cents(column: str) -> Column:
    """The nearest whole cent, half a cent goes up. Empty if the text is not a price.

    Less than one cent is empty too, so nothing later divides by zero.
    """
    exact = f.when(f.col(column).rlike(NUMBER), f.expr(f"try_cast(`{column}` AS DECIMAL(30, 20))"))
    whole = f.round(exact * 100, 0).cast("int")
    return f.when(whole >= 1, whole)


def stock() -> Column:
    return f.regexp_extract("file", r"([^/]+)\.csv$", 1)


def silver(bronze: DataFrame) -> DataFrame:
    """Nothing is repaired or removed here. The checks look for empty and double rows."""
    return bronze.select(
        stock().alias("stock"),
        f.expr("try_cast(Date AS DATE)").alias("date"),
        cents("Close").alias("cents"),
        f.expr("CASE WHEN Volume RLIKE '^[0-9]+$' THEN try_cast(Volume AS BIGINT) END").alias(
            "volume"
        ),
    )
