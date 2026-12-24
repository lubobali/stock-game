"""Approve the moves of the AIs, after a complete rehearsal on this computer.

approve_ai.py KEY_FOLDER RELEASE_FOLDER PIPELINE_FOLDER

It plays every move again and sends the results through the real gate, into a temporary database.
Only then it writes the name of the release to approved_ai.json. It prints no price.
"""

import json
import sys
import tempfile
from pathlib import Path

import psycopg
from approve import read_key
from local_postgres import local_postgres

from stock_pipeline.ai_gate import AI, publish_results, read_market, set_up_results
from stock_pipeline.ai_play import play_again, read_games
from stock_pipeline.ai_results import RESULT_COLUMNS, result_tables
from stock_pipeline.fingerprint import Tables, version_of
from stock_pipeline.publish import MARKET, set_up
from stock_pipeline.release import check_folder
from stock_pipeline.shelf import live_on, save


def rehearse(key: Tables, release: Path) -> Tables:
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
        moves, games = read_games(release)
        market = read_market(game, prices.version, {row.level for row in games})
        tables = result_tables(play_again(moves, games, *market))
        publish_results(game, tables, prices, live_on(game, AI))
        return tables


def main(key_folder: str, release_folder: str, pipeline: str) -> None:
    key, release = read_key(Path(key_folder)), Path(release_folder)
    approved = json.loads((Path(pipeline) / "approved.json").read_text("utf-8"))["rows"]
    if version_of(key) not in approved.values():
        sys.exit("The key has rows that are not the approved ones.")
    check_folder(release, release.name)
    tables = rehearse(key, release)
    text = json.dumps({"release": release.name}, indent=2) + "\n"
    (Path(pipeline) / "approved_ai.json").write_text(text)
    print(f"Approved: {len({row[0] for row in tables['ai_results']})} open levels")
    for row in tables["ai_leaderboard"]:
        named = zip(RESULT_COLUMNS["ai_leaderboard"], row, strict=True)
        print(", ".join(f"{name} {value}" for name, value in named))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
