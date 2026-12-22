"""Profit, % return and ranking. Everything is exact until it is shown."""

from collections.abc import Iterable, Mapping
from fractions import Fraction

from stock_engine.errors import BadRoundError
from stock_engine.limits import check_whole, is_whole, short
from stock_engine.portfolio import Portfolio
from stock_engine.rounding import round_half_away


def _check_exact(value: object) -> None:
    """Only exact numbers may decide a place. A decimal like 0.1 is already rounded."""
    if not isinstance(value, Fraction) and not is_whole(value):
        raise BadRoundError(f"a score must be exact, got {short(value)}")


def held_profit(portfolio: Portfolio, prices: Mapping[str, int]) -> dict[str, Fraction]:
    """For each stock, the exact profit or loss in cents on the shares still held."""
    return {held.stock: held.shares * prices[held.stock] - held.paid for held in portfolio.holdings}


def percent_return(total: int, start_cash: int) -> Fraction | None:
    """The exact return in percent. None (N/A) if the round started with no money."""
    check_whole(total, "total", 0)
    check_whole(start_cash, "starting cash", 0)
    return Fraction(100 * (total - start_cash), start_cash) if start_cash else None


def show_percent(exact: Fraction | None) -> str:
    """Two decimals, for display only.

    >>> show_percent(Fraction(-5, 2))
    '-2.50%'
    """
    if exact is None:
        return "N/A"
    hundredths = round_half_away(exact * 100)
    whole, part = divmod(abs(hundredths), 100)
    return f"{'-' if hundredths < 0 else ''}{whole}.{part:02}%"


def average_return(returns: Iterable[Fraction | None]) -> Fraction | None:
    """The exact average, without N/A rounds. None if nothing is left."""
    known = [value for value in returns if value is not None]
    for value in known:
        _check_exact(value)
    return sum(known, Fraction(0)) / len(known) if known else None


def average_return_per_player(
    returns: Mapping[str, Mapping[str, Fraction | None]],
) -> dict[str, Fraction]:
    """Each player's average over the same rounds. returns is player -> round -> % return."""
    rounds = [set(by_round) for by_round in returns.values()]
    if any(names != rounds[0] for names in rounds):
        raise BadRoundError("all players must have played the same rounds")
    averages = {}
    for player, by_round in returns.items():
        for name, value in by_round.items():
            if any((other[name] is None) != (value is None) for other in returns.values()):
                raise BadRoundError(f"round {name} is N/A for some players but not for others")
        average = average_return(by_round.values())
        if average is None:
            raise BadRoundError(f"{player} has no score to rank")
        averages[player] = average
    return averages


def places(scores: Mapping[str, int | Fraction]) -> dict[str, int]:
    """Each player's place, best first. Equal scores share a place: 1, 1, 3."""
    for score in scores.values():
        _check_exact(score)
    best_first = sorted(scores, key=lambda player: scores[player], reverse=True)
    return {
        player: 1 + sum(other > scores[player] for other in scores.values())
        for player in best_first
    }
