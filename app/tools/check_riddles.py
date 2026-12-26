"""Which sets of stocks can be played with the Joker's riddle? It prints no price.

python tools/check_riddles.py DATA_FOLDER     Reads the running database of run_local.py
"""

import sys
from collections import Counter
from pathlib import Path

import psycopg

from stock_app.hints import read_shown
from stock_app.market import read_round
from stock_app.riddle import NoRiddleError, make_riddle
from stock_app.rules import LEVELS_TO_WIN, PARTS

PLAYED_BY_BOTS = 10


def problem(connection: psycopg.Connection, version: str, level: int) -> str | None:
    """None if all three parts have a riddle, with every share and on every level of the game."""
    game = read_round(connection, version, level)
    for start in PARTS:
        shown = read_shown(connection, version, level, start)
        try:
            for step in range(1, LEVELS_TO_WIN + 1):
                for share in (0, 500, 1_000):
                    make_riddle(game, start, shown, share=share, level=step)
        except NoRiddleError as why:
            return str(why)
    return None


def main(folder: str) -> None:
    socket = (Path(folder) / "postmaster.pid").read_text().splitlines()[4]
    with psycopg.connect(host=socket, user="game", dbname="postgres") as connection:
        connection.read_only = True
        (version,) = connection.execute("SELECT version FROM market.live").fetchone()
        question = "SELECT DISTINCT level FROM market.levels WHERE version = %s ORDER BY level"
        levels = [level for (level,) in connection.execute(question, [version])]
        found = {level: problem(connection, version, level) for level in levels}
    good = [level for level, why in found.items() if why is None]
    print(f"{len(good)} of {len(levels)} sets can be played: {good}")
    print("Not usable:", dict(Counter(why for why in found.values() if why)))
    print("Next 20 for the bots:", [level for level in good if level > PLAYED_BY_BOTS][:20])


if __name__ == "__main__":
    main(*sys.argv[1:])
