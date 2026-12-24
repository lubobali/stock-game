"""The whole job for the results of the AIs: play again, save as tables, and send to the game."""

from collections.abc import Sequence
from pathlib import Path

import psycopg
from pyspark.sql import SparkSession

from stock_pipeline.ai_gate import AI, publish_results, read_market, set_up_results
from stock_pipeline.ai_play import play_again, read_games
from stock_pipeline.ai_results import RESULT_COLUMNS, result_tables
from stock_pipeline.publish import let_read, live, set_up
from stock_pipeline.shelf import GateError, Live, live_on, name_of

TEXT = {"player", "status", "problem", "slot", "side", "round_id"}


def send_results(
    spark: SparkSession, schema: str, folder: Path, game: psycopg.Connection, app: str
) -> Live:
    """`folder` is the approved release. Returns what is live now."""
    set_up(game)
    set_up_results(game)
    let_read(game, app)
    expected, prices = live_on(game, AI), live(game)
    moves, games = read_games(folder)
    rounds, best = read_market(game, prices.version, {row.level for row in games})
    tables = result_tables(play_again(moves, games, rounds, best))
    for name, rows in tables.items():
        write_table(spark, f"{schema}.{name}", _types(name), rows)
    # The game gets what is really in the tables, and only if nothing changed on the way.
    saved = {
        name: [tuple(row) for row in spark.table(f"{schema}.{name}").collect()] for name in tables
    }
    if name_of(AI, saved) != name_of(AI, tables):
        raise GateError("the rows in the tables are not the same as the calculated rows")
    return publish_results(game, saved, prices, expected)


def _types(name: str) -> str:
    return ", ".join(f"{c} {'string' if c in TEXT else 'long'}" for c in RESULT_COLUMNS[name])


def write_table(spark: SparkSession, table: str, columns: str, rows: Sequence[tuple]) -> None:
    spark.createDataFrame(rows, columns).write.mode("overwrite").saveAsTable(table)
