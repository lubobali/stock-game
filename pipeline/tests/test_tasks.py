"""The whole way on this computer: made-up price files in, a live version out."""

import runpy
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import psycopg
import pytest
from local_postgres import local_postgres
from market import Market
from pyspark.sql import DataFrame, SparkSession

from stock_pipeline import tasks
from stock_pipeline.publish import GateError, live_version, set_up

SCHEMA = "test_prices"
PIPELINE = Path(tasks.__file__).parent / "pipeline.py"


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, str]]:
    with local_postgres(tmp_path_factory.mktemp("postgres") / "data") as settings:
        yield settings


@pytest.fixture
def game(server: dict[str, str]) -> Iterator[psycopg.Connection]:
    with psycopg.connect(
        host=server["PGHOST"], user="game", dbname="postgres", autocommit=True
    ) as connection:
        connection.execute("DROP SCHEMA IF EXISTS market CASCADE")
        set_up(connection)
        yield connection


@pytest.fixture
def schema(spark: SparkSession) -> Iterator[str]:
    spark.sql(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
    spark.sql(f"CREATE SCHEMA {SCHEMA}")
    yield SCHEMA
    spark.sql(f"DROP SCHEMA {SCHEMA} CASCADE")


def run_pipeline(market: Market, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the real pipeline.py. Only the part that Databricks does is replaced: it saves the
    result of every function as a table with the same name."""
    market.write(folder)
    spark = market.spark
    settings = {"code": str(PIPELINE.parents[1]), "release": str(folder), "level_count": "2"}
    for name, value in settings.items():
        spark.conf.set(f"stock_game.{name}", value)
    tables: list[Callable[[], DataFrame]] = []

    def materialized_view(comment: str) -> Callable:
        return tables.append

    monkeypatch.setattr("pyspark.pipelines.materialized_view", materialized_view)
    monkeypatch.setattr(sys, "path", [*sys.path])
    runpy.run_path(str(PIPELINE))
    names = [table.__name__ for table in tables]
    assert names == ["bronze", "silver", "levels", "level_prices", "level_clues", "checks"]
    spark.catalog.setCurrentDatabase(SCHEMA)
    for table in tables:
        table().write.mode("overwrite").saveAsTable(f"{SCHEMA}.{table.__name__}")
    spark.catalog.setCurrentDatabase("default")


def test_two_runs_and_a_bad_one(
    spark: SparkSession,
    schema: str,
    game: psycopg.Connection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    market = Market(spark)
    tasks.start(spark, schema, "run-1", "engine-1", game)
    run_pipeline(market, tmp_path, monkeypatch)
    tasks.solve(spark, schema, "run-1")
    first = tasks.send(spark, schema, "run-1", game)
    assert live_version(game) == first
    assert game.execute("SELECT count(*) FROM market.level_prices").fetchone() == (2 * 5 * 281,)
    assert game.execute("SELECT count(*) FROM market.perfect_answers").fetchone() == (2,)

    # The second run finds everything done: it calculates and changes nothing.
    monkeypatch.setattr("stock_pipeline.perfect.best_play", None)
    tasks.start(spark, schema, "run-2", "engine-1", game)
    tasks.solve(spark, schema, "run-2")
    assert tasks.send(spark, schema, "run-2", game) == first
    assert game.execute("SELECT count(*) FROM market.versions").fetchone() == (1,)

    # Bad data on a day that no level uses: the answers still work, and only the gate stops it.
    market.files["DDD"][5]["Volume"] = "0"
    tasks.start(spark, schema, "run-3", "engine-1", game)
    run_pipeline(market, tmp_path, monkeypatch)
    tasks.solve(spark, schema, "run-3")
    with pytest.raises(GateError, match="volume is over 0"):
        tasks.send(spark, schema, "run-3", game)
    assert live_version(game) == first


def test_a_step_of_a_run_that_did_not_start_is_refused(
    spark: SparkSession, schema: str, game: psycopg.Connection
) -> None:
    tasks.start(spark, schema, "run-1", "engine-1", game)
    with pytest.raises(GateError, match="didn't start"):
        tasks.solve(spark, schema, "run-2")
    with pytest.raises(GateError, match="didn't start"):
        tasks.send(spark, schema, "run-2", game)


def test_the_job_file_and_the_code_fit_together() -> None:
    """Every file that databricks.yml names exists, and price files never go along."""
    root = Path(__file__).parents[2]
    text = (root / "databricks.yml").read_text()
    named = {word for word in text.replace('"', " ").split() if word.startswith("./pipeline/")}
    assert named
    assert all((root / name).is_file() for name in named)
    assert "paths: [app, engine, ENGINE_FINGERPRINT, pipeline]" in text
    approved = (root / "prices" / "release.txt").read_text().strip()
    assert f"default: {approved}" in text
