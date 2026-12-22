"""Game rules and exact money math for the stock game.

What other projects use:
- game_round: GameRound checks the data of a round
- portfolio: Portfolio.start gives a player the starting cash
- play: Order, play_day and play_round follow the trading rules
- best: best_play finds the perfect answer, and orders_for turns it into orders
- results: profit, % return, averages and places
- errors: BadRoundError means that our own data is wrong

Everything else is internal and expects data that is already checked.
"""
