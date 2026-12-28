"""Has every fair card of the ten questions exactly one answer, on all real sets? Prints no price.

Then a program plays 3,000 games, to see which questions a player gets.

python tools/check_cards.py SOCKET_FOLDER     Only reads. The shares of the player are made up.
"""

import sys
from collections import Counter, defaultdict
from random import Random

import psycopg
from solver import read_card

from stock_app.business import industry_of
from stock_app.card_page import show_card
from stock_app.cards import WORDS, Card
from stock_app.choice import TWO_HINTS, choose
from stock_app.past import Past, read_names, read_past
from stock_app.patterns import possible
from stock_app.rules import JOKER_DAYS, RULES

GAMES = 3_000
MONEY = (80_000, 150_000, 250_000, 400_000)


def _fits(card: Card, stocks: dict[str, Past]) -> list[str]:
    if card.about is None:
        return read_card(show_card(card).model_dump())
    wanted = industry_of(card.about)
    return [slot for slot, one in stocks.items() if industry_of(one.stock) == wanted]


def _own(dice: Random, stocks: dict[str, Past]) -> dict[str, int]:
    """Made-up shares of 2 to 5 stocks."""
    slots = dice.sample(sorted(stocks), dice.randrange(2, 6))
    return {slot: dice.choice(MONEY) // stocks[slot].now for slot in slots}


def play_games(moments: dict[tuple[int, int], list[Card]], levels: list[int]) -> None:
    """A player with 80% right answers. Also a second game, after the first one."""
    dice = Random(2)
    types, most, first, second = Counter(), Counter(), Counter(), Counter()
    for _ in range(GAMES):
        before: Counter[str] = Counter()
        for number in (1, 2):
            here = _one_game(dice, moments, dice.sample(levels, 7), before)
            if number == 1 and sum(here.values()) >= 15:
                types[len(here)] += 1
                most[max(here.values())] += 1
            (first if number == 1 else second).update(here)
            before += here
    print(f"games with 15 questions or more: {types.total()}. Different kinds:", _sorted(types))
    print("the kind that came most often came so many times:", _sorted(most))
    for name, found in (("game 1", first), ("game 2", second)):
        shares = {kind: f"{n / found.total():.0%}" for kind, n in found.most_common()}
        print(f"{name}: {shares}")


def _one_game(dice: Random, moments: dict, levels: list[int], before: Counter[str]) -> Counter[str]:
    here: Counter[str] = Counter()
    stage, hearts = 1, 3
    for level in levels:
        right = True
        for day in JOKER_DAYS[RULES]:
            card = choose(moments[level, day], here, before, stage, dice.randrange)
            here[card.kind if card else TWO_HINTS] += 1
            right = dice.random() < 0.8
            if not right:
                break
        stage, hearts = stage + right, hearts - (not right)
        if not hearts or stage > 5:
            break
    return here


def _sorted(found: Counter[int]) -> dict[int, int]:
    return dict(sorted(found.items()))


def main(socket: str) -> None:
    dice = Random(1)
    moments: Counter[str] = Counter()
    traps: Counter[str] = Counter()
    wrong, kinds, fair = [], defaultdict(list), {}
    with psycopg.connect(host=socket, user="game", dbname="postgres") as connection:
        connection.read_only = True
        (version,) = connection.execute("SELECT version FROM market.live").fetchone()
        question = "SELECT DISTINCT level FROM market.levels WHERE version = %s ORDER BY level"
        levels = [level for (level,) in connection.execute(question, [version])]
        names = read_names(connection, version)
        for level in levels:
            for day in JOKER_DAYS[RULES]:
                stocks = read_past(connection, version, level, day)
                cards = fair[level, day] = possible(stocks, _own(dice, stocks), names)
                wrong += [(level, day, c.kind) for c in cards if _fits(c, stocks) != [c.answer]]
                moments.update({card.kind for card in cards})
                traps.update({card.kind for card in cards if card.trap})
                kinds[len({card.kind for card in cards})].append((level, day))
    print(f"{len(levels)} sets, {sum(map(len, kinds.values()))} moments. Not one answer: {wrong}")
    for kind in WORDS:
        print(f"{kind:16} possible {moments[kind]:4}, with a trap {traps[kind]:4}")
    print("different kinds at one moment:", {n: len(found) for n, found in sorted(kinds.items())})
    for name, some in (("the 10 sets with bots", levels[:10]), ("all sets", levels)):
        print(f"\n{name}")
        play_games(fair, some)


if __name__ == "__main__":
    main(*sys.argv[1:])
