"""Make a separate test copy of the price job, with made-up prices.

trial.py NEW_FOLDER RELEASES_FOLDER APP_LOGIN [bad-prices | bad-levels]

Everything in it is called stock-game-two-gates. It has its own tables, files, pipeline and job, and
it sends to the copy `trial` of the game's database, never to the real one. The steps are read
from the real databricks.yml. The approved files of `bad-prices` have a mistake for every check of
gate 1, and those of `bad-levels` for every check of gate 2. It needs PYTHONPATH=tests.
"""

import csv
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path

import yaml
from market import PICKS, Market
from stock_prices.rounds import Pick

from stock_pipeline.fingerprint import HISTORY, version_of
from stock_pipeline.release import fingerprints
from stock_pipeline.silver import COLUMNS

ROOT = Path(__file__).parents[2]
NAME = "stock-game-two-gates"
DATABASE = "${resources.postgres_projects.game_database.id}/branches/production"
TRIAL_DATABASE = "projects/stock-game/branches/trial"
APP = "${resources.apps.stock_game.service_principal_client_id}"
THIRD = Pick(3, ("EEE", "DDD", "FFF", "AAA", "BBB"), 260)
KEPT = {
    "schemas": "price_tables",
    "volumes": "price_files",
    "pipelines": "price_pipeline",
    "jobs": "price_job",
}


def trial_bundle(text: str, release: str, level_count: int, app: str) -> dict:
    """The real job, with other names and another database."""
    text = text.replace(DATABASE, TRIAL_DATABASE).replace(APP, app)
    bundle = yaml.safe_load(text)
    resources = {kind: {key: bundle["resources"][kind][key]} for kind, key in KEPT.items()}
    resources["schemas"]["price_tables"]["name"] = NAME.replace("-", "_")
    resources["schemas"]["price_tables"]["comment"] = "A test with made-up prices."
    resources["pipelines"]["price_pipeline"]["name"] = NAME
    resources["jobs"]["price_job"]["name"] = NAME
    resources["jobs"]["price_job"]["schedule"]["pause_status"] = "PAUSED"  # Only by hand
    for kind in ("schemas", "volumes"):
        del resources[kind][KEPT[kind]]["lifecycle"]
    variables = {"release": {"default": release}, "level_count": {"default": level_count}}
    trial = {
        "bundle": {"name": NAME},
        "sync": bundle["sync"],
        "variables": variables,
        "resources": resources,
        "targets": {"main": bundle["targets"]["main"]},
    }
    left = json.dumps(trial)
    for real in ("stock_game_prices", "production", "stock-game-prices", "postgres_projects"):
        if real in left:
            raise ValueError(f"the trial still has {real} in it")
    return trial


def bad_prices(folder: Path) -> None:
    """One for each kind. Only the names of the checks may ever be shown."""

    def change(stock: str, row: int, column: str, value: str) -> None:
        files[stock][row][COLUMNS.index(column)] = value

    paths = sorted((folder / "prices").glob("*.csv"))
    files = {path.stem: list(csv.reader(path.read_text().splitlines())) for path in paths}
    change("AAA", 6, "Volume", "0")
    change("BBB", 7, "Close", "0.0")
    change("CCC", 8, "Volume", "-5")
    del files["DDD"][9]
    files["EEE"].insert(10, files["EEE"][9])
    change("FFF", 11, "Stock Splits", "x")
    files["FFF"][12].append("one value too many")
    for path in paths:
        path.write_text("".join(",".join(row) + "\n" for row in files[path.stem]))


def bad_levels(folder: Path) -> None:
    """The stock prices are good, but one level has a stock that doesn't exist."""
    path = folder / "levels.csv"
    text = path.read_text()
    if text.count("3,B,DDD,") != 1:
        raise ValueError("the made-up levels are not the ones that I know")
    path.write_text(text.replace("3,B,DDD,", "3,B,XXX,"))


MISTAKES: dict[str, Callable[[Path], object]] = {
    "good": lambda _: None,
    "bad-prices": bad_prices,
    "bad-levels": bad_levels,
}


def make_release(
    market: Market, releases: Path, engine: str, damage: Callable[[Path], object] = MISTAKES["good"]
) -> str:
    draft = releases / "draft"
    draft.mkdir()  # Stops if files of an older try are still there.
    market.write(draft)
    damage(draft)
    manifest = json.dumps({"engine": engine, "files": fingerprints(draft)}).encode()
    (draft / "manifest.json").write_bytes(manifest)
    name = sha256(manifest).hexdigest()
    draft.rename(releases / name)
    return name


def main(folder: str, releases: str, app: str, kind: str = "good") -> None:
    if not re.fullmatch("[0-9a-f-]{36}", app):
        sys.exit("This is not the login of an app.")
    new = Path(folder)
    new.mkdir()
    code = subprocess.run(
        ["git", "ls-files", "app", "engine", "ENGINE_FINGERPRINT", "pipeline"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    for name in code:
        (new / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, new / name)
    engine = (ROOT / "ENGINE_FINGERPRINT").read_text().strip()
    market = Market(None, picks=[*PICKS, THIRD])
    rows, history = version_of(market.answer_key(engine)), market.history()
    release = make_release(market, Path(releases), engine, MISTAKES[kind])
    approved = {"release": release, "rows": {"3": rows}}
    approved["history"] = version_of({"silver": history}, HISTORY)
    (new / "pipeline" / "approved.json").write_text(json.dumps(approved, indent=2) + "\n")
    bundle = trial_bundle((ROOT / "databricks.yml").read_text(), release, 3, app)
    (new / "databricks.yml").write_text(yaml.safe_dump(bundle, sort_keys=False))
    print(release)


if __name__ == "__main__":
    main(*sys.argv[1:])
