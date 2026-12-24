"""One step of the prices job on Databricks.

run_step.py CODE_FOLDER STEP SCHEMA RUN ENDPOINT RELEASE_FOLDER LEVEL_COUNT APP

STEP is start, solve or send.
"""

import sys
from pathlib import Path

from databricks.sdk import WorkspaceClient
from pyspark.sql import SparkSession

FOLDERS = ("pipeline/src", "engine/src", "engine/tools", "app/jobs")


def main(code: str, step: str, *rest: str) -> None:
    root = Path(code)
    sys.path[:0] = [str(root / folder) for folder in FOLDERS]
    from stock_pipeline.errors import safe_message

    try:
        run_step(root, step, *rest)
    except Exception as problem:
        # An error text can have a price in it, and it would go to the log.
        message = safe_message(problem)
    else:
        return
    sys.exit(f"{step} failed. {message}")


def run_step(
    root: Path,
    step: str,
    schema: str,
    run: str,
    endpoint: str,
    release: str,
    level_count: str,
    app: str,
) -> None:
    from fingerprint import check_copy
    from lakebase import open_database

    from stock_pipeline import tasks
    from stock_pipeline.release import WrongFilesError, approved_rows, check_folder

    spark = SparkSession.builder.getOrCreate()
    if step == "solve":
        tasks.solve(spark, schema, run)
        return
    if step not in ("start", "send"):
        raise ValueError(step)
    with open_database(WorkspaceClient(), endpoint) as game:
        # Ends the change that connecting may have started. The gate opens its own.
        game.autocommit = True
        name = Path(release).name
        approved = approved_rows(root / "pipeline" / "approved.json", name, int(level_count))
        if step == "send":
            print(tasks.send(spark, schema, run, approved, game))
            return
        check_copy(root)
        engine = check_folder(Path(release), name)
        if engine != (root / "ENGINE_FINGERPRINT").read_text().strip():
            raise WrongFilesError("the price files were made for another engine")
        tasks.start(spark, schema, run, engine, game, app)


if __name__ == "__main__":
    main(*sys.argv[1:])
