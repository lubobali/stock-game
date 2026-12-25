"""The complete job on this computer, with the steps, the order and the values of databricks.yml.

Only Databricks itself is replaced: it opens the database, and saves what pipeline.py makes.
"""

import json
import re
import runpy
import shutil
import sys
from collections.abc import Callable, Iterator
from functools import cache
from hashlib import sha256
from pathlib import Path

import lakebase
import psycopg
import pytest
import run_step
import yaml
from local_postgres import local_postgres
from market import Market
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import expr
from stock_engine.best import best_play

from stock_pipeline.fingerprint import HISTORY
from stock_pipeline.publish import COLUMNS, Live, live, set_up, version_of
from stock_pipeline.release import fingerprints
from stock_pipeline.tasks import ANSWERS, ORDERS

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
                assert task["pipeline_task"] == {
                    "pipeline_id": "${resources.pipelines.price_pipeline.id}"
                }
                self.build(run)
            else:
                step = task["spark_python_task"]
                assert (ROOT / step["python_file"]).samefile(run_step.__file__)
                run_step.main(*(self.fill_in(value, run) for value in step["parameters"]))
            (after or {}).get(task["task_key"], lambda: None)()

    def build(self, run: str) -> None:
        for name, value in PIPELINE["configuration"].items():
            self.spark.conf.set(name, self.fill_in(value, run))
        tables: list[Callable[[], DataFrame]] = []

        def materialized_view(comment: str) -> Callable:
            return tables.append

        self.patch.setattr("pyspark.pipelines.materialized_view", materialized_view)
        runpy.run_path(str(ROOT / PIPELINE["libraries"][0]["file"]["path"]))
        self.spark.catalog.setCurrentDatabase(SCHEMA)
        for table in tables:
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


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, str]]:
    with local_postgres(tmp_path_factory.mktemp("postgres") / "data") as settings:
        server = {"host": settings["PGHOST"], "user": "game", "dbname": "postgres"}
        with psycopg.connect(**server, autocommit=True) as game:
            game.execute(f'CREATE ROLE "{APP}" LOGIN')
        yield server


@pytest.fixture
def job(
    spark: SparkSession, tmp_path: Path, server: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> Iterator[Job]:
    with psycopg.connect(**server, autocommit=True) as game:
        game.execute("DROP SCHEMA IF EXISTS market CASCADE")
        set_up(game)
    spark.sql(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
    spark.sql(f"CREATE SCHEMA {SCHEMA}")
    yield Job(spark, tmp_path, server, monkeypatch)
    spark.sql(f"DROP SCHEMA {SCHEMA} CASCADE")


def test_every_published_table_is_the_answer_key_and_a_second_run_changes_nothing(
    job: Job,
) -> None:
    job.run("run-1")
    first = job.live()
    assert first == Live(version_of(job.rows), 1)
    published = job.published()
    for name in COLUMNS:
        assert sorted(published[name], key=repr) == sorted(job.rows[name], key=repr), name
    assert job.published_history() == job.history

    # Everything is known, so the slow engine must not run again.
    job.patch.setattr("stock_pipeline.perfect.best_play", None)
    job.run("run-2")
    assert job.live() == first
    assert job.published() == published
    assert job.published_history() == job.history


def day_2_on_day_1(table: DataFrame) -> DataFrame:
    moved = table.where("day = 2").withColumn("day", expr("1"))
    return table.where("day <> 1").unionByName(moved)


def low_answers(job: Job) -> None:
    """Saved answers that are possible, but not the best: only waiting."""
    for name, columns in {"perfect_answers": ANSWERS, "perfect_orders": ORDERS}.items():
        job.save(name, job.spark.createDataFrame(job.rows[name], columns))
    waiting = {"slot": expr("string(NULL)"), "side": expr("'wait'"), "shares": expr("0")}
    job.change("perfect_orders", lambda t: t.withColumns(waiting).distinct())
    job.change("perfect_answers", lambda t: t.withColumn("total", expr("1000000")))


def without(table: str, rows: str) -> Callable[[Job], None]:
    return lambda job: job.change(table, lambda t: t.where(f"NOT ({rows})"))


@pytest.mark.parametrize(
    ("step", "damage"),
    [
        ("build", without("level_prices", "day = 9")),
        ("solve", without("level_prices", "level = 2 AND slot = 'A' AND day = 9")),
        ("solve", without("level_clues", "level = 2 AND day = 9")),
        ("solve", without("perfect_orders", "day = 9")),
        ("solve", lambda job: job.change("level_prices", day_2_on_day_1)),
        ("solve", low_answers),
        ("start", low_answers),  # The next step finds and uses them again.
        ("build", lambda job: job.change("checks", lambda t: t.unionByName(t))),
        # No level uses this day, but the long chart does.
        ("solve", without("silver", "stock = 'FFF' AND date = '2017-01-03'")),
    ],
)
def test_rows_that_are_damaged_between_two_steps_never_reach_the_game(
    job: Job, step: str, damage: Callable[[Job], None]
) -> None:
    job.patch.setattr("stock_pipeline.perfect.best_play", remembered)
    with pytest.raises(SystemExit, match="failed"):
        job.run("run-1", {step: lambda: damage(job)})
    assert job.live() == Live(None, 0)


def test_a_stop_between_the_answers_and_the_orders_is_repaired(job: Job) -> None:
    job.patch.setattr("stock_pipeline.perfect.best_play", remembered)
    first_level_only = without("perfect_orders", "level = 2")

    def stop() -> None:
        first_level_only(job)
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        job.run("run-1", {"solve": stop})
    assert job.live() == Live(None, 0)
    job.run("run-2")
    assert job.live() == Live(version_of(job.rows), 1)


def test_bad_prices_stop_before_the_perfect_answers(job: Job) -> None:
    job.market.files["DDD"][5]["Volume"] = "0"  # A day that no level uses
    release = job.release
    shutil.rmtree(release)
    job.release = job.make_release()
    rows = {"2": version_of(job.rows)}
    text = json.dumps({"release": job.release.name, "rows": rows, "history": "not used"})
    (job.code / "pipeline" / "approved.json").write_text(text)
    job.patch.setattr("stock_pipeline.perfect.best_play", None)
    with pytest.raises(SystemExit, match=r"solve failed.*volume is over 0"):
        job.run("run-1")
    assert job.live() == Live(None, 0)


def test_another_complete_release_is_refused(job: Job) -> None:
    job.market.files["DDD"][5]["Volume"] = "7"
    job.release = job.make_release()
    with pytest.raises(SystemExit, match=r"start failed.*not the approved release"):
        job.run("run-1")


def test_another_engine_is_refused(job: Job) -> None:
    (job.code / "engine" / "src" / "new.py").write_text("")
    with pytest.raises(SystemExit, match=r"start failed. CopyError"):
        job.run("run-1")


def test_the_app_can_read_everything_and_change_nothing(job: Job) -> None:
    start = in_order(JOB["tasks"])[0]["spark_python_task"]["parameters"]
    run_step.main(*(job.fill_in(value, "run-1") for value in start))
    tables = [*COLUMNS, "versions", "live", "history_versions", "price_history", "history_of"]
    changes = (
        "INSERT INTO {} DEFAULT VALUES",
        "DELETE FROM {}",
        "TRUNCATE {}",
        "DROP TABLE {}",
    )
    with psycopg.connect(**{**job.settings, "user": APP}) as app:
        for table in tables:
            app.execute(f"SELECT * FROM market.{table}")
            for change in changes:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    app.execute(change.format(f"market.{table}"))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            app.execute("CREATE TABLE market.mine (id integer)")


def test_a_step_of_another_run_is_refused(job: Job) -> None:
    start, *_, send = in_order(JOB["tasks"])
    for task, run in ((start, "run-1"), (send, "run-2")):
        values = [job.fill_in(v, run) for v in task["spark_python_task"]["parameters"]]
        if task is send:
            with pytest.raises(SystemExit, match="didn't start"):
                run_step.main(*values)
        else:
            run_step.main(*values)


def test_an_unexpected_error_never_shows_its_text(
    job: Job, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(*_: object) -> None:
        raise ValueError("price 987654")

    job.patch.setattr("stock_pipeline.tasks.solve", broken)
    with pytest.raises(SystemExit) as problem:
        job.run("run-1")
    assert "ValueError" in str(problem.value)
    assert "987654" not in str(problem.value) + str(capsys.readouterr())
    assert problem.value.__context__ is None


def test_the_tables_of_the_job_do_not_know_the_approval(job: Job) -> None:
    """If they did, somebody could change the approval together with the data."""
    start = in_order(JOB["tasks"])[0]["spark_python_task"]["parameters"]
    run_step.main(*(job.fill_in(value, "run-1") for value in start))
    saved = job.spark.table(f"{SCHEMA}.job_start")
    assert saved.columns == ["run", "engine", "version", "changes"]


def test_the_job_is_safe_to_start() -> None:
    assert JOB["max_concurrent_runs"] == 1
    assert JOB["schedule"]["pause_status"] == "PAUSED"
    assert all(task["timeout_seconds"] for task in JOB["tasks"])
    assert JOB["email_notifications"]["on_failure"] == ["${workspace.current_user.userName}"]
    assert BUNDLE["sync"]["paths"] == ["app", "engine", "ENGINE_FINGERPRINT", "pipeline"]


def test_the_approved_release_is_the_same_everywhere() -> None:
    name = (ROOT / "prices" / "release.txt").read_text().strip()
    approved = json.loads((ROOT / "pipeline" / "approved.json").read_text())
    assert name == BUNDLE["variables"]["release"]["default"] == approved["release"]
    assert str(BUNDLE["variables"]["level_count"]["default"]) in approved["rows"]
    assert approved["rows"].keys() == {"3", "100"}
    rows = list(approved["rows"].values())
    assert all(re.fullmatch("[0-9a-f]{64}", row) and len(set(row)) > 4 for row in rows)
    assert rows[0] != rows[1]
