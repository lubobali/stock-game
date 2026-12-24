"""Approve the moves of the AIs, after a complete rehearsal on this computer.

approve_ai.py KEY_FOLDER RELEASE_FOLDER PIPELINE_FOLDER ENGINE_FILE

It plays every move again and sends the results through the real gate, into a temporary database.
Only then it writes approved_ai.json: the name of the release, and the fingerprints of the prices
and the results. Databricks must have the same prices and get the same results. It prints no price.
"""

import json
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path

import psycopg
from approve import read_key
from local_postgres import local_postgres

from stock_pipeline.ai_gate import AI, publish_results, read_market, set_up_results
from stock_pipeline.ai_play import play_again, read_games
from stock_pipeline.ai_results import RESULT_COLUMNS, result_tables
from stock_pipeline.fingerprint import Tables, version_of
from stock_pipeline.publish import MARKET, set_up
from stock_pipeline.release import read_folder
from stock_pipeline.shelf import live_on, name_of, save


def rehearse(key: Tables, files: Mapping[str, bytes]) -> Tables:
    with (
        tempfile.TemporaryDirectory() as data,
        local_postgres(Path(data) / "data") as settings,
        psycopg.connect(
            host=settings["PGHOST"], user="game", dbname="postgres", autocommit=True
        ) as game,
    ):
        set_up(game)
        set_up_results(game)
        prices = save(game, MARKET, key, live_on(game, MARKET), lambda _: None)
        moves, games = read_games(files)
        market = read_market(game, prices.version, {row.level for row in games})
        tables = result_tables(play_again(moves, games, *market))
        publish_results(game, tables, prices, live_on(game, AI))
        return tables


def main(key_folder: str, release_folder: str, pipeline: str, engine_file: str) -> None:
    key, release = read_key(Path(key_folder)), Path(release_folder)
    approved = json.loads((Path(pipeline) / "approved.json").read_text("utf-8"))["rows"]
    if version_of(key) not in approved.values():
        sys.exit("The key has rows that are not the approved ones.")
    engine, files = read_folder(release, release.name)
    if engine != Path(engine_file).read_text("utf-8").strip():
        sys.exit("The moves were made with another engine.")
    tables = rehearse(key, files)
    approval = {
        "release": release.name,
        "prices": version_of(key),
        "results": name_of(AI, tables),
    }
    text = json.dumps(approval, indent=2) + "\n"
    (Path(pipeline) / "approved_ai.json").write_text(text)
    print(f"Approved: {len({row[0] for row in tables['ai_results']})} open levels")
    for row in tables["ai_leaderboard"]:
        named = zip(RESULT_COLUMNS["ai_leaderboard"], row, strict=True)
        print(", ".join(f"{name} {value}" for name, value in named))


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*sys.argv[1:])
