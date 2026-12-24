"""The test copy on Databricks must never touch the real places."""

from pathlib import Path

import pytest
import yaml
from trial import trial_bundle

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
