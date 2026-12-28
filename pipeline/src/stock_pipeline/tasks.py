"""The steps of the job around the pipeline: start, solve and send.

Every step gets the number of the run. `start` writes down what was true when the run began, so
a later step can't mix up two runs.
"""

from typing import NamedTuple

import psycopg
from pyspark.sql import SparkSession

from stock_pipeline.fingerprint import HISTORY
from stock_pipeline.history import check_history, save_history
from stock_pipeline.perfect import Answer, OrderRow, PriceRow, perfect_answers
from stock_pipeline.publish import (
    COLUMNS,
    GateError,
    Live,
    check_results,
    let_read,
    live,
    publish,
    set_up,
)

ANSWERS = "level int, round_id string, limit int, engine string, total int"
ORDERS = "level int, day int, slot string, side string, shares int"


class Start(NamedTuple):
    """What was true when the run began."""

    run: str
    engine: str
    live: Live


def start(
    spark: SparkSession, schema: str, run: str, engine: str, game: psycopg.Connection, app: str
) -> None:
    """`app` is the login of the app in the game's database."""
    set_up(game)
    let_read(game, app)
    row = [(run, engine, *live(game))]
    columns = "run string, engine string, version string, changes long"
    table = spark.createDataFrame(row, columns)
    table.write.mode("overwrite").saveAsTable(f"{schema}.job_start")


def _started(spark: SparkSession, schema: str, run: str) -> Start:
    rows = spark.table(f"{schema}.job_start").collect()
    if len(rows) != 1 or rows[0]["run"] != run:
        raise GateError("this run didn't start, or a newer one did")
    row = rows[0]
    return Start(row["run"], row["engine"], Live(row["version"], row["changes"]))


def _results(spark: SparkSession, schema: str) -> list[tuple[str, int]]:
    """The checks of both gates. They are read again here, so a missing one stops the job too."""
    tables = (spark.table(f"{schema}.{name}") for name in ("stock_checks", "level_checks"))
    return [(row["name"], row["bad"]) for table in tables for row in table.collect()]


def solve(spark: SparkSession, schema: str, run: str) -> None:
    """Find the perfect answers that are missing, and play all of them again.

    A saved answer can still be damaged so that it is possible, but not the best. The gate finds
    that, because the answers are part of the approved fingerprint.
    """
    engine = _started(spark, schema, run).engine
    check_results(_results(spark, schema))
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


def send(
    spark: SparkSession,
    schema: str,
    run: str,
    approved: str,
    approved_history: str,
    game: psycopg.Connection,
) -> Live:
    """Put everything through the gate. Returns what is live now.

    What is approved comes from the code, never from a table: a table could be changed. If saving
    the history fails, no new level can be opened, and the next run does it again.
    """
    begin = _started(spark, schema, run)
    tables = {name: _rows(spark, schema, name) for name in COLUMNS}
    history = _rows(spark, schema, "silver")
    check_history(history, approved_history)
    now = publish(game, tables, _results(spark, schema), approved, begin.live)
    save_history(game, history, approved_history, approved)
    return now


def _rows(spark: SparkSession, schema: str, name: str) -> list[tuple]:
    columns = [f"`{column}`" for column in (COLUMNS | HISTORY)[name]]
    return [tuple(row) for row in spark.table(f"{schema}.{name}").select(*columns).collect()]
