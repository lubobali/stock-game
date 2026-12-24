"""The complete job for the AI results on this computer, with the values of databricks.yml."""

import json
import shutil
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import lakebase
import psycopg
import pytest
import run_step
import yaml
from ai_games import all_games, right_results, save_release, saved, show_prices, shown
from fingerprint import fingerprint
from local_postgres import local_postgres
from pyspark.sql import SparkSession

from stock_pipeline import ai_tasks, release
from stock_pipeline.ai_gate import AI, set_up_results
from stock_pipeline.ai_results import RESULT_COLUMNS
from stock_pipeline.publish import MARKET, set_up
from stock_pipeline.shelf import Live, live_on, name_of

SCHEMA = "test_ai"
APP = "0a1b-the-app"
ROOT = Path(__file__).parents[2]
BUNDLE = yaml.safe_load((ROOT / "databricks.yml").read_text())
JOB = BUNDLE["resources"]["jobs"]["ai_job"]
VOLUME = BUNDLE["resources"]["volumes"]["ai_moves"]


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, str]]:
    with local_postgres(tmp_path_factory.mktemp("postgres") / "data") as settings:
        server = {"host": settings["PGHOST"], "user": "game", "dbname": "postgres"}
        with psycopg.connect(**server, autocommit=True) as game:
            game.execute(f'CREATE ROLE "{APP}" LOGIN')
        yield server


class Job:
    def __init__(
        self, spark: SparkSession, folder: Path, server: dict[str, str], patch: pytest.MonkeyPatch
    ) -> None:
        self.spark, self.folder, self.server, self.patch = spark, folder, server, patch
        self.code = folder / "code"
        for name in ("engine/src", "engine/tools", "app/jobs", "pipeline/src"):
            shutil.copytree(ROOT / name, self.code / name)
        self.engine = fingerprint(self.code / "engine")
        (self.code / "ENGINE_FINGERPRINT").write_text(self.engine)
        patch.setattr(run_step, "WorkspaceClient", lambda: None)
        patch.setattr(lakebase, "open_database", lambda *_: psycopg.connect(**server))
        patch.setattr(sys, "path", [*sys.path])
        with self.game() as game:
            self.prices = live_on(game, MARKET).version
        self.right = right_results(*all_games((1, 2)))
        self.use(*all_games((1, 2)), results=self.right)

    def use(self, moves: list, games: list, engine: str | None = None, results: str = "") -> None:
        """This release is uploaded and approved, with these results."""
        folder = save_release(self.folder / "volume", moves, games, engine or self.engine)
        approved = self.code / "pipeline" / "approved_ai.json"
        approved.write_text(
            json.dumps({"release": folder.name, "prices": self.prices, "results": results})
        )
        self.release = folder

    def run(self) -> None:
        (task,) = JOB["tasks"]
        step = task["spark_python_task"]
        assert (ROOT / step["python_file"]).samefile(run_step.__file__)
        run_step.main(*(self.fill_in(value) for value in step["parameters"]))

    def fill_in(self, text: str) -> str:
        values = {
            "/Volumes/workspace/${resources.schemas.price_tables.name}/"
            "${resources.volumes.ai_moves.name}": str(self.folder / "volume"),
            "workspace.${resources.schemas.price_tables.name}": SCHEMA,
            "${workspace.file_path}": str(self.code),
            "${resources.postgres_projects.game_database.id}": "database",
            "${resources.apps.stock_game.service_principal_client_id}": APP,
        }
        for name, value in values.items():
            text = text.replace(name, value)
        assert "$" not in text
        return text

    def game(self) -> psycopg.Connection:
        return psycopg.connect(**self.server, autocommit=True)

    def live(self) -> Live:
        with self.game() as game:
            return live_on(game, AI)


@pytest.fixture
def job(
    spark: SparkSession, tmp_path: Path, server: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> Iterator[Job]:
    with psycopg.connect(**server, autocommit=True) as game:
        game.execute("DROP SCHEMA IF EXISTS market CASCADE")
        set_up(game)
        set_up_results(game)
        show_prices(game, (1, 2, 3))
    spark.sql(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
    spark.sql(f"CREATE SCHEMA {SCHEMA}")
    yield Job(spark, tmp_path, server, monkeypatch)
    spark.sql(f"DROP SCHEMA {SCHEMA} CASCADE")


def test_the_results_reach_the_game_and_a_second_run_changes_nothing(job: Job) -> None:
    job.run()
    first = job.live()
    assert first.changes == 1
    with job.game() as game:
        assert shown(game) == first.version
        found = saved(game, first.version)
    assert len(found["ai_results"]) == 2 * 6
    # The same rows are in the tables on Databricks.
    delta = {
        name: [tuple(row) for row in job.spark.table(f"{SCHEMA}.{name}").collect()]
        for name in RESULT_COLUMNS
    }
    assert name_of(AI, delta) == first.version
    job.run()
    assert job.live() == first


def test_the_first_run_makes_its_own_tables(job: Job) -> None:
    with job.game() as game:
        game.execute("DROP VIEW market.ai_shown")
        for name in ("ai_live", *RESULT_COLUMNS, "ai_versions"):
            game.execute(f"DROP TABLE market.{name}")
    job.run()
    assert job.live().changes == 1


def test_a_changed_file_is_refused(job: Job) -> None:
    with (job.release / "moves.csv").open("a") as file:
        file.write("Claude,1,1,2,B,buy,1,\n")
    with pytest.raises(SystemExit, match=r"ai failed.*changed: moves\.csv"):
        job.run()
    assert job.live() == Live(None, 0)


def same_money_other_moves() -> tuple[list, list]:
    """Stock C never moves. So one share of it, and an invented refusal, change no total."""
    moves, games = all_games((1, 2))
    found = [n for n, m in enumerate(moves) if (m.player, m.level) == ("Claude", 1)]
    second, third = found[1], found[2]
    moves[second] = moves[second]._replace(number=1, slot="C", side="buy", shares=1)
    moves[third] = moves[third]._replace(problem="refused")
    return moves, games


def test_a_file_that_changes_after_the_check_has_no_effect(job: Job) -> None:
    other = save_release(job.folder / "other", *same_money_other_moves()) / "moves.csv"
    check = release.compare

    def change_after(expected: dict, found: dict) -> None:
        check(expected, found)
        shutil.copy(other, job.release / "moves.csv")

    job.patch.setattr(release, "compare", change_after)
    job.run()
    with job.game() as game:
        assert name_of(AI, saved(game, job.live().version)) == job.right


def test_other_moves_with_the_same_totals_are_stopped_before_anything_is_written(
    job: Job,
) -> None:
    moves, games = same_money_other_moves()
    assert right_results(moves, games) != job.right
    job.use(moves, games, results=job.right)
    with pytest.raises(SystemExit, match="not the approved results"):
        job.run()
    assert job.live() == Live(None, 0)
    assert job.spark.sql(f"SHOW TABLES IN {SCHEMA}").count() == 0


def test_a_release_that_is_not_approved_is_refused(job: Job) -> None:
    (job.code / "pipeline" / "approved_ai.json").write_text(
        json.dumps({"release": "0" * 64, "results": ""})
    )
    with pytest.raises(SystemExit, match=r"ai failed\. WrongFilesError"):
        job.run()


def test_moves_that_were_made_with_another_engine_are_refused(job: Job) -> None:
    job.use(*all_games((1, 2)), engine="old")
    with pytest.raises(SystemExit, match="another engine"):
        job.run()
    (job.code / "engine" / "src" / "new.py").write_text("")
    with pytest.raises(SystemExit, match="CopyError"):
        job.run()


def test_a_wrong_total_is_refused_without_showing_it(
    job: Job, capsys: pytest.CaptureFixture[str]
) -> None:
    moves, games = all_games((1, 2))
    job.use(moves, [games[0]._replace(total=987_654), *games[1:]])
    with pytest.raises(SystemExit, match="another total") as problem:
        job.run()
    assert "987654" not in str(problem.value) + str(capsys.readouterr())
    assert job.live() == Live(None, 0)


def test_rows_that_changed_in_the_tables_are_found(job: Job) -> None:
    write = ai_tasks.write_table

    def damage(spark: SparkSession, table: str, columns: str, rows: list[tuple]) -> None:
        write(spark, table, columns, rows[1:] if table.endswith("ai_days") else rows)

    job.patch.setattr(ai_tasks, "write_table", damage)
    with pytest.raises(SystemExit, match="not the approved results"):
        job.run()
    assert job.live() == Live(None, 0)


def test_the_app_can_read_the_results_and_change_nothing(job: Job) -> None:
    job.run()
    changes: tuple[Callable[[str], str], ...] = (
        lambda t: f"INSERT INTO {t} (version) VALUES ('x')",
        lambda t: f"DELETE FROM {t}",
        lambda t: f"UPDATE {t} SET version = NULL",
        lambda t: f"TRUNCATE {t}",
        lambda t: f"DROP TABLE {t}",
    )
    with psycopg.connect(**{**job.server, "user": APP}, autocommit=True) as app:
        assert shown(app) == job.live().version
        for name in (*RESULT_COLUMNS, "ai_versions", "ai_live"):
            assert app.execute(f"SELECT * FROM market.{name}").fetchone()
            for change in changes:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    app.execute(change(f"market.{name}"))
        with pytest.raises(psycopg.Error):
            app.execute("DELETE FROM market.ai_shown")


def test_the_job_is_safe_to_start() -> None:
    assert JOB["max_concurrent_runs"] == 1
    assert "schedule" not in JOB  # Only by hand, after new answers are approved
    assert all(task["timeout_seconds"] for task in JOB["tasks"])
    assert JOB["email_notifications"]["on_failure"] == ["${workspace.current_user.userName}"]
    assert VOLUME["lifecycle"]["prevent_destroy"]
    assert VOLUME["schema_name"] == "${resources.schemas.price_tables.name}"


def test_results_for_other_prices_stay_out(job: Job) -> None:
    """Only a price of level 3 is different, and the AIs didn't play it."""
    with job.game() as game:
        show_prices(game, (1, 2, 3), other=3)
    with pytest.raises(SystemExit, match="other prices than the rehearsal"):
        job.run()
    assert job.live() == Live(None, 0)
