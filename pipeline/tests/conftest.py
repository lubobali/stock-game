import os
import subprocess
import sys
from collections.abc import Iterator

import pytest
from pyspark.sql import SparkSession

# Spark starts its own Python helpers. They must be the same Python as the tests.
os.environ["PYSPARK_PYTHON"] = sys.executable

if sys.platform == "darwin":
    # Spark 4 needs Java 17, and a Mac often has more than one Java.
    os.environ["JAVA_HOME"] = subprocess.run(
        ["/usr/libexec/java_home", "-F", "-v", "17"], check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture(scope="session")
def spark(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SparkSession]:
    session = (
        SparkSession.builder.master("local[2]")
        .config("spark.sql.warehouse.dir", str(tmp_path_factory.mktemp("tables")))
        .config("spark.ui.enabled", "false")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.sql.shuffle.partitions", "1")
        .config("spark.default.parallelism", "1")
        # Small tables: compiling special code for each question would take longer than the answer.
        .config("spark.sql.codegen.wholeStage", "false")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    yield session
    session.stop()
