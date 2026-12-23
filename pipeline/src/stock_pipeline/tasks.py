"""The steps of the job around the pipeline: start, solve and send.

Every step gets the number of the run. `start` writes down what was true when the run began, so
a later step can't mix up two runs.
"""

import psycopg
from pyspark.sql import SparkSession

from stock_pipeline.perfect import Answer, OrderRow, PriceRow, perfect_answers
from stock_pipeline.publish import COLUMNS, GateError, live_version, publish, set_up

ANSWERS = "level int, round_id string, limit int, engine string, total int"
ORDERS = "level int, day int, slot string, side string, shares int"


def start(
    spark: SparkSession, schema: str, run: str, engine: str, game: psycopg.Connection
) -> None:
    """Remember the live version and the engine of this run."""
    set_up(game)
    row = [(run, live_version(game), engine)]
    table = spark.createDataFrame(row, "run string, live_version string, engine string")
    table.write.mode("overwrite").saveAsTable(f"{schema}.job_start")


def _started(spark: SparkSession, schema: str, run: str) -> tuple[str | None, str]:
    rows = spark.table(f"{schema}.job_start").collect()
    if len(rows) != 1 or rows[0]["run"] != run:
        raise GateError("this run didn't start, or a newer one did")
    return rows[0]["live_version"], rows[0]["engine"]


def solve(spark: SparkSession, schema: str, run: str) -> None:
    """Find the perfect answers that are missing, and play all of them again."""
    _, engine = _started(spark, schema, run)
    answers_table, orders_table = f"{schema}.perfect_answers", f"{schema}.perfect_orders"
    known_answers, known_orders = [], []
    if spark.catalog.tableExists(answers_table) and spark.catalog.tableExists(orders_table):
        known_answers = [Answer(*row) for row in _rows(spark, schema, "perfect_answers")]
        known_orders = [OrderRow(*row) for row in _rows(spark, schema, "perfect_orders")]
    prices = spark.table(f"{schema}.level_prices").select("level", "slot", "day", "cents")
    rows = [PriceRow(*row) for row in prices.where("day >= 1").collect()]
    answers, orders = perfect_answers(rows, engine, known_answers, known_orders)
    spark.createDataFrame(answers, ANSWERS).write.mode("overwrite").saveAsTable(answers_table)
    spark.createDataFrame(orders, ORDERS).write.mode("overwrite").saveAsTable(orders_table)


def send(spark: SparkSession, schema: str, run: str, game: psycopg.Connection) -> str:
    """Put everything through the gate. Returns the live version."""
    expected, _ = _started(spark, schema, run)
    results = {row["name"]: row["bad"] for row in spark.table(f"{schema}.checks").collect()}
    tables = {name: _rows(spark, schema, name) for name in COLUMNS}
    return publish(game, tables, results, expected)


def _rows(spark: SparkSession, schema: str, name: str) -> list[tuple]:
    columns = [f"`{column}`" for column in COLUMNS[name]]
    return [tuple(row) for row in spark.table(f"{schema}.{name}").select(*columns).collect()]
