"""Has every fair card of the ten questions exactly one answer, on all real sets? Prints no price.

python tools/check_cards.py SOCKET_FOLDER     Only reads. The shares of the player are made up.
"""

import sys
from collections import Counter, defaultdict
from random import Random

import psycopg
from solver import read_card

from stock_app.business import industry_of
from stock_app.cards import WORDS, Card
from stock_app.past import Past, read_names, read_past
from stock_app.patterns import possible
from stock_app.rules import JOKER_DAYS, RULES

MONEY = (80_000, 150_000, 250_000, 400_000)


def _fits(card: Card, stocks: dict[str, Past]) -> list[str]:
    if card.about is None:
        return read_card(card)
    wanted = industry_of(card.about)
    return [slot for slot, one in stocks.items() if industry_of(one.stock) == wanted]


def main(socket: str) -> None:
    dice = Random(1)
    moments: Counter[str] = Counter()
    traps: Counter[str] = Counter()
    wrong, kinds = [], defaultdict(list)
    with psycopg.connect(host=socket, user="game", dbname="postgres") as connection:
        connection.read_only = True
        (version,) = connection.execute("SELECT version FROM market.live").fetchone()
        question = "SELECT DISTINCT level FROM market.levels WHERE version = %s ORDER BY level"
        levels = [level for (level,) in connection.execute(question, [version])]
        names = read_names(connection, version)
        for level in levels:
            for day in JOKER_DAYS[RULES]:
                stocks = read_past(connection, version, level, day)
                own = dice.sample(sorted(stocks), dice.randrange(2, 6))
                mine = {slot: dice.choice(MONEY) // stocks[slot].now for slot in own}
                cards = possible(stocks, mine, names)
                wrong += [(level, day, c.kind) for c in cards if _fits(c, stocks) != [c.answer]]
                moments.update({card.kind for card in cards})
                traps.update({card.kind for card in cards if card.trap})
                kinds[len({card.kind for card in cards})].append((level, day))
    print(f"{len(levels)} sets, {sum(map(len, kinds.values()))} moments. Not one answer: {wrong}")
    for kind in WORDS:
        print(f"{kind:16} possible {moments[kind]:4}, with a trap {traps[kind]:4}")
    print("different kinds at one moment:", {n: len(found) for n, found in sorted(kinds.items())})


if __name__ == "__main__":
    main(*sys.argv[1:])
