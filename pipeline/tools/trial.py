"""Make a separate test copy of the price job, with made-up prices.

trial.py NEW_FOLDER RELEASES_FOLDER APP_LOGIN [bad]

Everything in it is called stock-game-trial. It has its own tables, files, pipeline and job, and
it sends to the copy `trial` of the game's database, never to the real one. The steps are read
from the real databricks.yml. With `bad`, the approved files have planted mistakes, which only
the checks can find. It needs PYTHONPATH=tests.
"""

import json
import re
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import yaml
from market import PICKS, Market
from stock_prices.rounds import Pick

from stock_pipeline.fingerprint import HISTORY, version_of
from stock_pipeline.release import fingerprints

ROOT = Path(__file__).parents[2]
NAME = "stock-game-trial"
DATABASE = "${resources.postgres_projects.game_database.id}/branches/production"
TRIAL_DATABASE = "projects/stock-game/branches/trial"
APP = "${resources.apps.stock_game.service_principal_client_id}"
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
    resources["schemas"]["price_tables"]["name"] = "stock_game_trial"
    resources["schemas"]["price_tables"]["comment"] = "A test with made-up prices."
    resources["pipelines"]["price_pipeline"]["name"] = NAME
    resources["jobs"]["price_job"]["name"] = NAME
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


def plant_mistakes(market: Market) -> None:
    """One for each kind. Only the names of the checks may ever be shown."""
    files = market.files
    files["AAA"][5]["Volume"] = "0"
    files["BBB"][6]["Close"] = "0.0"
    files["CCC"][7]["Volume"] = "-5"
    del files["DDD"][8]
    files["EEE"].insert(9, dict(files["EEE"][8]))


def make_release(market: Market, releases: Path, engine: str) -> str:
    draft = releases / "draft"
    draft.mkdir()  # Stops if files of an older try are still there.
    market.write(draft)
    manifest = json.dumps({"engine": engine, "files": fingerprints(draft)}).encode()
    (draft / "manifest.json").write_bytes(manifest)
    name = sha256(manifest).hexdigest()
    draft.rename(releases / name)
    return name


def main(folder: str, releases: str, app: str, bad: str = "") -> None:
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
    third = Pick(3, ("EEE", "DDD", "FFF", "AAA", "BBB"), 260)
    market = Market(None, picks=[*PICKS, third])
    rows, history = version_of(market.answer_key(engine)), market.history()
    if bad:
        plant_mistakes(market)
    release = make_release(market, Path(releases), engine)
    approved = {"release": release, "rows": {"3": rows}}
    approved["history"] = version_of({"silver": history}, HISTORY)
    (new / "pipeline" / "approved.json").write_text(json.dumps(approved, indent=2) + "\n")
    bundle = trial_bundle((ROOT / "databricks.yml").read_text(), release, 3, app)
    (new / "databricks.yml").write_text(yaml.safe_dump(bundle, sort_keys=False))
    print(release)


if __name__ == "__main__":
    main(*sys.argv[1:])
