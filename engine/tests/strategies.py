"""Random rounds and random moves, good and bad, for the random tests."""

from hypothesis import strategies as st

from stock_engine.game_round import GameRound
from stock_engine.play import Order

NAMES = ("A", "B", "C")
SIDES = st.sampled_from(["buy", "sell"])


@st.composite
def rounds(draw: st.DrawFn) -> GameRound:
    stocks = NAMES[: draw(st.integers(1, 3))]
    row = st.tuples(*[st.integers(1, 40)] * len(stocks))
    prices = draw(st.lists(row, min_size=2, max_size=6))
    return GameRound(stocks, tuple(prices), draw(st.integers(0, 600)))


def careless_moves(stocks: tuple[str, ...]) -> st.SearchStrategy[list[Order]]:
    """Any orders at all. Most of them break a rule."""
    names = st.sampled_from([*stocks, "Z"])
    return st.lists(st.builds(Order, names, SIDES, st.integers(0, 40)), min_size=1, max_size=3)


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
