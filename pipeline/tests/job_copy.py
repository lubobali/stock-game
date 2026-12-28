"""The complete price job on this computer. Only Databricks itself is replaced."""

import json
import runpy
import shutil
import sys
from collections.abc import Callable
from functools import cache, wraps
from hashlib import sha256
from pathlib import Path

import lakebase
import psycopg
import pytest
import run_step
import yaml
from market import Market
from pyspark.sql import DataFrame, SparkSession
from stock_engine.best import best_play

from stock_pipeline.fingerprint import HISTORY
from stock_pipeline.publish import COLUMNS, Live, live, version_of
from stock_pipeline.release import fingerprints

SCHEMA = "test_prices"
APP = "0a1b-the-app"  # Its login has a name like this, which needs quotes.
ROOT = Path(__file__).parents[2]
BUNDLE = yaml.safe_load((ROOT / "databricks.yml").read_text())
JOB = BUNDLE["resources"]["jobs"]["price_job"]
PIPELINE = BUNDLE["resources"]["pipelines"]["price_pipeline"]


@cache
def right_rows(engine: str) -> dict[str, list[tuple]]:
    """What the other program makes of the made-up market. Slow, so only once."""
    return Market(None).answer_key(engine)


# The engine needs 10 seconds for a level. The first test calculates everything for real, the
# others remember an answer for exactly the same level.
remembered = cache(best_play)


def in_order(tasks: list[dict]) -> list[dict]:
    """The order in which Databricks starts them. Every task waits for exactly one other."""
    after = {task.get("depends_on", [{"task_key": None}])[0]["task_key"]: task for task in tasks}
    order, last = [], None
    while last in after:
        order.append(after[last])
        last = after[last]["task_key"]
    assert len(order) == len(tasks)
    return order


class Job:
    """A made-up market, a copy of the code, and an empty game."""

    def __init__(
        self, spark: SparkSession, folder: Path, game: dict[str, str], patch: pytest.MonkeyPatch
    ) -> None:
        self.spark, self.folder, self.patch = spark, folder, patch
        self.market = Market(spark)
        self.code = folder / "code"
        for name in ("engine/src", "engine/tools", "app/jobs", "pipeline/src"):
            shutil.copytree(ROOT / name, self.code / name)
        self.settings = {**game, "autocommit": True}
        patch.setattr(run_step, "WorkspaceClient", lambda: None)
        patch.setattr(lakebase, "open_database", lambda *_: psycopg.connect(**game))
        patch.setattr(sys, "path", [*sys.path])
        self.engine = run_step_engine(self.code)
        self.release = self.make_release()
        self.approve(self.release)

    def make_release(self) -> Path:
        draft = self.folder / "draft"
        self.market.write(draft)
        manifest = json.dumps({"engine": self.engine, "files": fingerprints(draft)}).encode()
        (draft / "manifest.json").write_bytes(manifest)
        return draft.rename(self.folder / sha256(manifest).hexdigest())

    def approve(self, release: Path) -> None:
        self.rows = {name: list(rows) for name, rows in right_rows(self.engine).items()}
        self.history = sorted(self.market.history())
        approved = {
            "release": release.name,
            "rows": {"2": version_of(self.rows)},
            "history": version_of({"silver": self.history}, HISTORY),
        }
        (self.code / "pipeline" / "approved.json").write_text(json.dumps(approved))

    def fill_in(self, text: str, run: str) -> str:
        values = {
            "workspace.${resources.schemas.price_tables.name}": SCHEMA,
            "/Volumes/workspace/${resources.schemas.price_tables.name}/"
            "${resources.volumes.price_files.name}/${var.release}": str(self.release),
            "${workspace.file_path}": str(self.code),
            "${var.level_count}": "2",
            "{{job.run_id}}": run,
            "${resources.postgres_projects.game_database.id}": "database",
            "${resources.apps.stock_game.service_principal_client_id}": APP,
        }
        for name, value in values.items():
            text = text.replace(name, value)
        assert "$" not in text
        assert "{" not in text
        return text

    def run(self, run: str, after: dict[str, Callable[[], object]] | None = None) -> None:
        """`after` does something right after a step, like a mistake or another job."""
        for task in in_order(JOB["tasks"]):
            if "pipeline_task" in task:
                part = task["pipeline_task"]
                assert part.keys() == {"pipeline_id", "refresh_selection"}
                assert part["pipeline_id"] == "${resources.pipelines.price_pipeline.id}"
                self.build(run, part["refresh_selection"])
            else:
                step = task["spark_python_task"]
                assert (ROOT / step["python_file"]).samefile(run_step.__file__)
                run_step.main(*(self.fill_in(value, run) for value in step["parameters"]))
            (after or {}).get(task["task_key"], lambda: None)()

    def build(self, run: str, only: list[str]) -> None:
        """Only the tables of this step. The others stay as they are."""
        for name, value in PIPELINE["configuration"].items():
            self.spark.conf.set(name, self.fill_in(value, run))
        tables: list[Callable[[], DataFrame]] = []

        def materialized_view(comment: str) -> Callable:
            return tables.append

        def expect_or_fail(name: str, good: str) -> Callable:
            """Like Databricks: one row that is not good stops the run, and nothing is saved."""

            def gate(table: Callable[[], DataFrame]) -> Callable[[], DataFrame]:
                @wraps(table)
                def checked() -> DataFrame:
                    bad = table().where(f"NOT coalesce({good}, false)").collect()
                    if bad:
                        raise SystemExit(f"{table.__name__} failed: {name}, {bad}")
                    return table()

                return checked

            return gate

        self.patch.setattr("pyspark.pipelines.materialized_view", materialized_view)
        # Only Databricks has it, and not the free Spark.
        self.patch.setattr("pyspark.pipelines.expect_or_fail", expect_or_fail, raising=False)
        self.tables = tables
        runpy.run_path(str(ROOT / PIPELINE["libraries"][0]["file"]["path"]))
        self.spark.catalog.setCurrentDatabase(SCHEMA)
        assert set(only) <= {table.__name__ for table in tables}
        for table in tables:
            if table.__name__ in only:
                self.save(table.__name__, table())
        self.spark.catalog.setCurrentDatabase("default")

    def save(self, name: str, table: DataFrame) -> None:
        assert not [column for column in table.columns if " " in column]
        table.write.mode("overwrite").saveAsTable(f"{SCHEMA}.{name}")

    def change(self, name: str, change: Callable[[DataFrame], DataFrame]) -> None:
        rows = change(self.spark.table(f"{SCHEMA}.{name}"))
        self.save(name, self.spark.createDataFrame(rows.collect(), rows.schema))

    def game(self) -> psycopg.Connection:
        return psycopg.connect(**self.settings)

    def live(self) -> Live:
        with self.game() as game:
            return live(game)

    def published(self) -> dict[str, list[tuple]]:
        with self.game() as game:
            question = "SELECT {} FROM market.{} WHERE version = (SELECT version FROM market.live)"
            return {
                name: game.execute(
                    question.format(", ".join(f'"{column}"' for column in columns), name)
                ).fetchall()
                for name, columns in COLUMNS.items()
            }

    def published_history(self) -> list[tuple]:
        """Found like the game finds it: from the live prices to their history."""
        question = """
            SELECT stock, date::text, cents, volume FROM market.price_history
            JOIN market.history_of ON history = version
            WHERE prices = (SELECT version FROM market.live) ORDER BY stock, date
        """
        with self.game() as game:
            return game.execute(question).fetchall()


def run_step_engine(code: Path) -> str:
    from fingerprint import fingerprint

    engine = fingerprint(code / "engine")
    (code / "ENGINE_FINGERPRINT").write_text(engine)
    return engine
