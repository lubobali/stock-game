"""The complete job on this computer, with the steps, the order and the values of databricks.yml.

Only Databricks itself is replaced: it opens the database, and saves what pipeline.py makes.
"""

import json
import re
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

import psycopg
import pytest
import run_step
from job_copy import APP, BUNDLE, JOB, PIPELINE, ROOT, SCHEMA, Job, in_order, remembered
from local_postgres import local_postgres
from market import DAYS
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import expr

from stock_pipeline import gold
from stock_pipeline.publish import COLUMNS, Live, set_up, version_of
from stock_pipeline.tasks import ANSWERS, ORDERS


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
        ("clean", without("silver", f"stock = 'AAA' AND date = '{DAYS[260]}'")),
        ("build", without("level_prices", "day = 9")),
        ("solve", without("level_prices", "level = 2 AND slot = 'A' AND day = 9")),
        ("solve", without("level_clues", "level = 2 AND day = 9")),
        ("solve", without("perfect_orders", "day = 9")),
        ("solve", lambda job: job.change("level_prices", day_2_on_day_1)),
        ("solve", low_answers),
        ("start", low_answers),  # The next step finds and uses them again.
        ("build", lambda job: job.change("stock_checks", lambda t: t.unionByName(t))),
        ("build", lambda job: job.change("level_checks", lambda t: t.unionByName(t))),
        ("build", without("stock_checks", "name = 'volume is over 0'")),
        ("build", without("level_checks", "name = 'clues are complete'")),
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


def approve_bad_prices(job: Job) -> None:
    job.market.files["DDD"][5]["Volume"] = "0"  # A day that no level uses
    shutil.rmtree(job.release)
    job.release = job.make_release()
    rows = {"2": version_of(job.rows)}
    text = json.dumps({"release": job.release.name, "rows": rows, "history": "not used"})
    (job.code / "pipeline" / "approved.json").write_text(text)


def test_bad_prices_stop_at_the_first_gate(job: Job) -> None:
    approve_bad_prices(job)
    job.patch.setattr("stock_pipeline.perfect.best_play", None)
    with pytest.raises(SystemExit, match=r"stock_gate failed.*volume is over 0"):
        job.run("run-1")
    assert job.live() == Live(None, 0)
    # The counts stay, so I can see what was wrong. Gold is not even built.
    counted = {
        row["name"]: row["bad"] for row in job.spark.table(f"{SCHEMA}.stock_checks").collect()
    }
    assert counted["volume is over 0"] == 1
    for table in ("levels", "level_prices", "level_clues"):
        assert not job.spark.catalog.tableExists(f"{SCHEMA}.{table}")


def test_bad_prices_leave_the_good_levels_and_the_game_alone(job: Job) -> None:
    job.patch.setattr("stock_pipeline.perfect.best_play", remembered)

    def gold_rows() -> list[list]:
        names = ("levels", "level_prices", "level_clues", "level_checks")
        return [sorted(job.spark.table(f"{SCHEMA}.{name}").collect()) for name in names]

    job.run("run-1")
    before = (job.live(), gold_rows())
    approve_bad_prices(job)
    with pytest.raises(SystemExit, match="stock_gate failed"):
        job.run("run-2")
    assert (job.live(), gold_rows()) == before


def test_every_table_belongs_to_one_step_and_gold_waits_for_the_first_gate(job: Job) -> None:
    clean, build = (
        task["pipeline_task"]["refresh_selection"]
        for task in in_order(JOB["tasks"])
        if "pipeline_task" in task
    )
    assert clean == ["bronze", "silver", "stock_checks", "stock_gate"]
    assert build == ["levels", "level_prices", "level_clues", "level_checks", "level_gate"]
    start = in_order(JOB["tasks"])[0]["spark_python_task"]["parameters"]
    run_step.main(*(job.fill_in(value, "run-1") for value in start))
    job.build("run-1", [])
    assert [table.__name__ for table in job.tables] == [*clean, *build]


def test_wrong_levels_stop_at_the_second_gate(job: Job) -> None:
    job.patch.setattr("stock_pipeline.perfect.best_play", None)
    right = gold.level_clues
    job.patch.setattr(gold, "level_clues", lambda prices: right(prices).where("day <> 9"))
    with pytest.raises(SystemExit, match=r"level_gate failed.*clues are complete"):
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
    # Databricks tries 6 times without this, and bad prices are still bad the sixth time.
    assert PIPELINE["configuration"]["pipelines.numUpdateRetryAttempts"] == "1"
    assert JOB["schedule"]["pause_status"] == "UNPAUSED"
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
