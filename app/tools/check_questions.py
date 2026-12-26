"""Does every set of stocks have a question on every day of the Joker? It prints no price.

python tools/check_questions.py DATA_FOLDER     Reads the running database of run_local.py
"""

import sys
from collections import Counter
from pathlib import Path
from random import Random

import psycopg

from stock_app.facts import read_facts
from stock_app.question import KINDS, Clue, ask

TIMES = 50


def main(folder: str) -> None:
    socket = (Path(folder) / "postmaster.pid").read_text().splitlines()[4]
    dice = Random(1)
    clues: Counter[Clue] = Counter()
    kinds: Counter[tuple[int, str]] = Counter()
    ways: dict[tuple[int, int], int] = {}
    short = 0
    with psycopg.connect(host=socket, user="game", dbname="postgres") as connection:
        connection.read_only = True
        (version,) = connection.execute("SELECT version FROM market.live").fetchone()
        question = "SELECT DISTINCT level FROM market.levels WHERE version = %s ORDER BY level"
        levels = [level for (level,) in connection.execute(question, [version])]
        for level in levels:
            for day in KINDS:
                facts = read_facts(connection, version, level, day)
                short += sum(one.year is None for one in facts.values())
                found = [ask(day, facts, {}, {}, dice.randrange) for _ in range(TIMES)]
                ways[level, day] = len({one.clues for one in found if one})
                for one in filter(None, found):
                    clues.update(one.clues)
                    kinds[day, one.kind] += 1
    print(f"{len(levels)} sets. Without a question:", [where for where, n in ways.items() if not n])
    for day in KINDS:
        found = [n for (_, on), n in ways.items() if on == day]
        print(f"day {day}: different questions seen, least {min(found)}, most {max(found)}")
    print("kinds:", {f"day {day} {kind}": n for (day, kind), n in sorted(kinds.items())})
    print(f"stocks without a number for 1 year: {short} of {5 * len(ways)}")
    print("clues:", {f"{clue.number} {clue.look}": n for clue, n in clues.most_common()})


if __name__ == "__main__":
    main(*sys.argv[1:])
