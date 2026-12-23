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
# A Databricks table may refuse a name with a space.
SAVED_COLUMNS = tuple(name.replace(" ", "_") for name in COLUMNS)
# At most 27 decimals with the exponent, so 28 decimals hold every one of these numbers exactly.
NUMBER = r"^[0-9]{1,8}(\.[0-9]{1,18})?(e-?[0-9])?$"
HIGHEST_PRICE = 1_000_000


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
    file = lines.select("*", "_metadata.file_name")
    return file.toDF(*SAVED_COLUMNS, "_rescued_data", "file")


def cents(column: str) -> Column:
    """The nearest whole cent, half a cent goes up. Empty if the text is not a price.

    Under one cent and over the highest price is empty too. The highest price is compared before
    rounding.
    """
    exact = f.when(f.col(column).rlike(NUMBER), f.expr(f"try_cast({column} AS DECIMAL(38, 28))"))
    whole = (f.round(exact, 2) * 100).cast("int")
    return f.when((exact <= HIGHEST_PRICE // 100) & (exact >= f.expr("0.005")), whole)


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
