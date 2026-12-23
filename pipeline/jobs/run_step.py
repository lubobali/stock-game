"""One step of the prices job on Databricks.

run_step.py CODE_FOLDER STEP SCHEMA RUN ENDPOINT RELEASE_FOLDER    STEP is start, solve or send
"""

import sys
from pathlib import Path

from databricks.sdk import WorkspaceClient
from pyspark.sql import SparkSession


def main(code: str, step: str, schema: str, run: str, endpoint: str, release: str) -> None:
    root = Path(code)
    folders = ("pipeline/src", "engine/src", "engine/tools", "app/jobs")
    sys.path[:0] = [str(root / folder) for folder in folders]
    from fingerprint import check_copy
    from lakebase import open_database

    from stock_pipeline import tasks
    from stock_pipeline.release import check_folder

    spark = SparkSession.builder.getOrCreate()
    if step == "solve":
        tasks.solve(spark, schema, run)
        return
    if step not in ("start", "send"):
        sys.exit(__doc__)
    with open_database(WorkspaceClient(), endpoint) as game:
        game.autocommit = True
        if step == "send":
            print(f"Live version: {tasks.send(spark, schema, run, game)}")
            return
        check_copy(root)
        engine = check_folder(Path(release), Path(release).name)
        if engine != (root / "ENGINE_FINGERPRINT").read_text().strip():
            sys.exit("The price files were made for another engine.")
        tasks.start(spark, schema, run, engine, game)


if __name__ == "__main__":
    main(*sys.argv[1:])
