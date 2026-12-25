"""Fill a database on this computer with the approved prices and AI results, to try the real game.

load_local.py DATA_FOLDER KEY_FOLDER RELEASE_FOLDER

Then start the page with it:  python tools/run_local.py DATA_FOLDER  (in the app folder)
DATA_FOLDER has real prices, so it must stay out of git. It prints no price.
"""

import sys
from pathlib import Path

import psycopg
from approve import read_key
from local_postgres import local_postgres

from stock_pipeline.ai_gate import AI, publish_results, read_market, set_up_results
from stock_pipeline.ai_play import play_again, read_games
from stock_pipeline.ai_results import result_tables
from stock_pipeline.fingerprint import HISTORY, version_of
from stock_pipeline.history import save_history
from stock_pipeline.publish import MARKET, set_up
from stock_pipeline.release import read_folder
from stock_pipeline.shelf import live_on, save


def main(data: str, key: str, release: str) -> None:
    folder = Path(release)
    _, files = read_folder(folder, folder.name)
    Path(data).parent.mkdir(exist_ok=True)
    with (
        local_postgres(Path(data)) as settings,
        psycopg.connect(
            host=settings["PGHOST"], user="game", dbname="postgres", autocommit=True
        ) as game,
    ):
        set_up(game)
        set_up_results(game)
        prices = save(game, MARKET, read_key(Path(key)), live_on(game, MARKET), lambda _: None)
        history = read_key(Path(key), HISTORY)
        save_history(game, history["silver"], version_of(history, HISTORY), prices.version)
        moves, games = read_games(files)
        market = read_market(game, prices.version, {row.level for row in games})
        tables = result_tables(play_again(moves, games, *market))
        publish_results(game, tables, prices, live_on(game, AI))
        print(f"Ready: {len({row[0] for row in tables['ai_results']})} open levels")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
