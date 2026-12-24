"""Play every saved move of the AIs again, with our engine and the approved prices.

The files come from `stock_players.export`. We believe nothing in them: every day must be there
once, and the engine must get exactly the same money.
"""

import csv
import io
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple, TypeVar

from stock_engine.game_round import GameRound
from stock_engine.play import DayResult, Order, Status, play_round

from stock_pipeline.gold import DAYS_PLAYED
from stock_pipeline.perfect import SLOTS, Answer

AIS = ("ChatGPT", "Claude", "Grok", "DeepSeek")
SIMPLE = ("Do nothing", "Random")  # Two players without any AI
UNUSABLE = ("too long", "refused", "wrong form")  # The answer had no orders that we could use
AGAINST_RULES = "against the rules"  # Decided by the engine, never by the files
UNKNOWN = "?"  # An AI invented a stock or a side


class MoveRow(NamedTuple):
    """One order. A day without orders has one row too: number 0, wait, no slot."""

    player: str
    level: int
    day: int
    number: int
    slot: str | None
    side: str
    shares: int
    problem: str | None


class GameRow(NamedTuple):
    player: str
    level: int
    round_id: str
    total: int


MOVE_COLUMNS, GAME_COLUMNS = MoveRow._fields, GameRow._fields


class PlayedDay(NamedTuple):
    status: str
    problem: str | None
    cash: int
    total: int


class PlayedGame(NamedTuple):
    """`orders` has only what really happened: day, slot, side, shares."""

    player: str
    level: int
    round_id: str
    total: int
    days: tuple[PlayedDay, ...]
    orders: list[tuple[int, str, str, int]]


Row = TypeVar("Row", MoveRow, GameRow)


class WrongMovesError(Exception):
    """These games stay out. The message has only names, levels, days and line numbers."""


def read_games(files: Mapping[str, bytes]) -> tuple[list[MoveRow], list[GameRow]]:
    """The content of the files, already checked against their fingerprints."""
    return _read(files, "moves.csv", MoveRow), _read(files, "games.csv", GameRow)


def _read(files: Mapping[str, bytes], name: str, row_type: Callable[..., Row]) -> list[Row]:
    types = row_type.__annotations__
    with io.StringIO(files[name].decode("utf-8"), newline="") as lines:
        reader = csv.reader(lines)
        if next(reader, None) != list(types):
            raise WrongMovesError(f"{name} has other columns")
        rows = []
        for number, line in enumerate(reader, 2):
            try:
                values = zip(types.values(), line, strict=True)
                rows.append(row_type(*(_value(kind, text) for kind, text in values)))
            except ValueError:
                # The value itself stays private.
                raise WrongMovesError(f"{name}, line {number} is damaged") from None
        return rows


def _value(kind: object, text: str) -> int | str | None:
    if kind is int:
        return int(text)
    if kind is str:
        return text
    return text or None


def play_again(
    moves: Sequence[MoveRow],
    games: Sequence[GameRow],
    rounds: Mapping[int, GameRound],
    best: Mapping[int, Answer],
) -> list[PlayedGame]:
    """`rounds` and `best` are the prices and the perfect answers that the game shows now."""
    moves_of: dict[tuple[str, int], list[MoveRow]] = defaultdict(list)
    for move in moves:
        moves_of[move.player, move.level].append(move)
    names = [(game.player, game.level) for game in games]
    if len(set(names)) != len(names):
        raise WrongMovesError("a game is there twice")
    if set(names) != moves_of.keys():
        raise WrongMovesError("the list of games and the moves don't fit")
    return [_play(game, moves_of[game.player, game.level], rounds, best) for game in games]


def _play(
    game: GameRow,
    moves: Sequence[MoveRow],
    rounds: Mapping[int, GameRound],
    best: Mapping[int, Answer],
) -> PlayedGame:
    if game.player not in (*AIS, *SIMPLE):
        raise WrongMovesError("there is an unknown player")
    if game.level not in rounds or game.level not in best:
        raise WrongMovesError("the game doesn't have a level of these moves")
    where = f"{game.player}, level {game.level}"
    level, answer = rounds[game.level], best[game.level]
    if not game.round_id == level.round_id == answer.round_id:
        raise WrongMovesError(f"{where}: played with other prices")
    days = _days(moves, where)
    results = play_round(level, [orders for orders, _ in days])
    if results[-1].total != game.total:
        raise WrongMovesError(f"{where}: another total than on the computer that asked the AI")
    if game.total > answer.total:
        raise WrongMovesError(f"{where}: better than the perfect answer")
    played, really = [], []
    for day, (result, (orders, problem)) in enumerate(
        zip(results, [*days, ([], None)], strict=True), 1
    ):
        played.append(_day(result, problem))
        if result.status is Status.PLAYED:
            really += [(day, order.stock, order.side, order.shares) for order in orders]
    return PlayedGame(game.player, game.level, game.round_id, game.total, tuple(played), really)


def _day(result: DayResult, problem: str | None) -> PlayedDay:
    """The engine's own reason can have an amount of money in it, so we only say which kind."""
    if result.status is Status.BROKEN:
        problem = AGAINST_RULES
    status = Status.BROKEN if problem else result.status
    return PlayedDay(status.value, problem, result.portfolio.cash, result.total)


def _days(moves: Sequence[MoveRow], where: str) -> list[tuple[list[Order], str | None]]:
    """The orders and the problem of days 1 to 29. Every day must be complete."""
    by_day: dict[int, list[MoveRow]] = defaultdict(list)
    for move in sorted(moves, key=lambda move: (move.day, move.number)):
        by_day[move.day].append(move)
    if by_day.keys() != set(range(1, DAYS_PLAYED)):
        raise WrongMovesError(f"{where}: a day is missing or too many")
    return [_orders(rows, f"{where}, day {day}") for day, rows in sorted(by_day.items())]


def _orders(rows: Sequence[MoveRow], where: str) -> tuple[list[Order], str | None]:
    first = rows[0]
    if first.number == 0:
        if len(rows) > 1:
            raise WrongMovesError(f"{where}: there twice")
        if (first.slot, first.side, first.shares) != (None, "wait", 0):
            raise WrongMovesError(f"{where}: a wait with an order")
        if first.problem not in (None, *UNUSABLE):
            raise WrongMovesError(f"{where}: an unknown problem")
        return [], first.problem
    if [row.number for row in rows] != list(range(1, len(rows) + 1)):
        raise WrongMovesError(f"{where}: an order is missing or there twice")
    for row in rows:
        known = row.slot in (*SLOTS, UNKNOWN) and row.side in ("buy", "sell", UNKNOWN)
        if not known or row.problem is not None:
            raise WrongMovesError(f"{where}: an unknown order")
    return [Order(row.slot, row.side, row.shares) for row in rows], None
