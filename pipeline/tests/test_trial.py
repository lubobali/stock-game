"""The test copy on Databricks must never touch the real places."""

from pathlib import Path

import pytest
import yaml
from market import PICKS, Market
from pyspark.sql import SparkSession
from trial import MISTAKES, THIRD, make_release, trial_bundle

from stock_pipeline.checks import LEVEL_CHECKS, STOCK_CHECKS, level_checks, stock_checks
from stock_pipeline.gold import level_clues, level_prices
from stock_pipeline.silver import bronze, silver

TEXT = (Path(__file__).parents[2] / "databricks.yml").read_text()


def test_the_trial_has_the_same_steps_but_its_own_places() -> None:
    real = yaml.safe_load(TEXT)["resources"]["jobs"]["price_job"]
    trial = trial_bundle(TEXT, "made-up", 3, "the-app")
    assert trial["resources"].keys() == {"schemas", "volumes", "pipelines", "jobs"}
    assert all(len(things) == 1 for things in trial["resources"].values())
    job = trial["resources"]["jobs"]["price_job"]
    assert [task["task_key"] for task in job["tasks"]] == [t["task_key"] for t in real["tasks"]]
    assert job["schedule"]["pause_status"] == "PAUSED"
    steps = [task["spark_python_task"] for task in job["tasks"] if "spark_python_task" in task]
    for step in steps:
        assert "projects/stock-game/branches/trial/endpoints/primary" in step["parameters"]
        assert "the-app" in step["parameters"]


def test_a_real_place_that_is_left_stops_the_trial() -> None:
    changed = TEXT.replace("comment: Stock prices and levels.", "comment: x")
    changed = changed.replace("description: Builds the levels", "description: production")
    with pytest.raises(ValueError, match="production"):
        trial_bundle(changed, "made-up", 3, "the-app")


@pytest.mark.parametrize("kind", ["good", "bad-prices", "bad-levels"])
def test_every_check_has_its_own_planted_mistake(
    spark: SparkSession, tmp_path: Path, kind: str
) -> None:
    """Else a check that never finds anything would look fine on Databricks."""
    market = Market(None, picks=[*PICKS, THIRD])
    folder = tmp_path / make_release(market, tmp_path, "engine-1", MISTAKES[kind])
    raw = bronze(spark, str(folder / "prices")).cache()  # Databricks saves it as a table
    clean = silver(raw)
    stocks, days, levels = (
        spark.read.csv(str(folder / f"{name}.csv"), schema=columns, header=True)
        for name, columns in {
            "stocks": "stock string, name string",
            "trading_days": "date date",
            "levels": "level int, slot string, stock string, name string,"
            " first_date date, last_date date",
        }.items()
    )
    prices = level_prices(clean, levels)
    first = stock_checks(raw, clean, stocks, days)
    second = level_checks(clean, levels, prices, level_clues(prices), stocks, days, 3)
    found = [{name for name, bad in part.collect() if bad} for part in (first, second)]
    if kind == "bad-prices":
        assert found[0] == set(STOCK_CHECKS)
    else:
        assert found == [set(), set(LEVEL_CHECKS) if kind == "bad-levels" else set()]


def test_files_of_an_older_try_stop_the_trial(tmp_path: Path) -> None:
    (tmp_path / "draft").mkdir()
    with pytest.raises(FileExistsError):
        make_release(Market(None), tmp_path, "engine-1")
