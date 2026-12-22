"""Random rounds and random moves, good and bad, for the random tests."""

from random import Random

from hypothesis import strategies as st

from stock_engine.game_round import GameRound
from stock_engine.play import Order

NAMES = ("A", "B", "C", "D", "E")
SIDES = st.sampled_from(["buy", "sell"])


@st.composite
def rounds(draw: st.DrawFn) -> GameRound:
    stocks = NAMES[: draw(st.integers(1, 5))]
    highest_price, most_cash = draw(st.sampled_from([(40, 600), (1_000_000, 10_000_000)]))
    row = st.tuples(*[st.integers(1, highest_price)] * len(stocks))
    prices = draw(st.lists(row, min_size=2, max_size=6))
    return GameRound(stocks, tuple(prices), draw(st.integers(0, most_cash)))


def careless_moves(stocks: tuple[str, ...]) -> st.SearchStrategy[list[Order]]:
    """Any orders at all. Most of them break a rule."""
    names = st.sampled_from([*stocks, "Z"])
    return st.lists(st.builds(Order, names, SIDES, st.integers(0, 40)), min_size=1, max_size=5)


@st.composite
def rounds_with_moves(draw: st.DrawFn) -> tuple[GameRound, list[list[Order]]]:
    """A round and one move per trading day. About 1 move in 4 is careless, the rest are legal.

    To propose legal moves, this keeps its own simple count of cash and shares.
    It doesn't use the engine, so it can't hide the engine's mistakes.
    """
    game = draw(rounds())
    cash, held = game.start_cash, dict.fromkeys(game.stocks, 0)
    moves: list[list[Order]] = []
    for row in game.prices[:-1]:
        if draw(st.integers(0, 3)) == 3:
            # If this happens to be legal, our count is off and later moves may break. That's fine.
            moves.append(draw(careless_moves(game.stocks)))
            continue
        move = []
        for stock, price in zip(game.stocks, row, strict=True):
            change = draw(st.integers(-held[stock], cash // price))
            if change:
                move.append(Order(stock, "buy" if change > 0 else "sell", abs(change)))
                held[stock] += change
                cash -= change * price
        moves.append(draw(st.permutations(move)))
    return game, moves


def long_round(seed: int, days: int) -> tuple[GameRound, list[list[Order]]]:
    """A long round with up to 5 orders a day. The same seed always gives the same round."""
    rng = Random(seed)
    highest, cash = (300, 10_000_000) if seed % 2 == 0 else (90_000, 1_000_000)
    prices = tuple(tuple(rng.randint(1, highest) for _ in NAMES) for _ in range(days))
    game = GameRound(NAMES, prices, cash)
    return game, random_moves(rng, game)


def random_moves(rng: Random, game: GameRound, *, always_legal: bool = False) -> list[list[Order]]:
    """Random legal moves. Unless always_legal, every 7th move buys one share too many."""
    cash, held = game.start_cash, dict.fromkeys(game.stocks, 0)
    moves: list[list[Order]] = []
    for number, row in enumerate(game.prices[:-1], start=1):
        priced = list(zip(game.stocks, row, strict=True))
        if number % 7 == 0 and not always_legal:
            total = cash + sum(held[name] * price for name, price in priced)
            moves.append([Order(game.stocks[0], "buy", total // row[0] + 1)])
            continue
        move = []
        for name, price in priced:
            change = rng.randint(-held[name], cash // price) if rng.random() < 0.7 else 0
            if change:
                move.append(Order(name, "buy" if change > 0 else "sell", abs(change)))
                held[name] += change
                cash -= change * price
        rng.shuffle(move)
        moves.append(move)
    return moves
