"""Made-up games of the AIs: as rows, as a release folder and in the game's database."""

import csv
import json
import random
from collections.abc import Sequence
from hashlib import sha256
from pathlib import Path

import psycopg
from stock_engine.game_round import GameRound
from stock_engine.play import Order, play_round

from stock_pipeline.ai_gate import AI
from stock_pipeline.ai_play import (
    AIS,
    GAME_COLUMNS,
    MOVE_COLUMNS,
    SIMPLE,
    GameRow,
    MoveRow,
    play_again,
)
from stock_pipeline.ai_results import RESULT_COLUMNS, result_tables
from stock_pipeline.perfect import SLOTS, START_CASH, Answer
from stock_pipeline.publish import MARKET
from stock_pipeline.release import fingerprints
from stock_pipeline.shelf import Live, live_on, name_of, read_rows, save

PLAYERS = (*AIS, *SIMPLE)


def made_up_game(level: int) -> GameRound:
    """Stock A goes up by 1 dollar every day, stock B goes down, and the others stay."""
    days = [(1_000 * level + 100 * day, 9_000 - 100 * day, 500, 600, 700) for day in range(1, 31)]
    return GameRound(SLOTS, tuple(days), START_CASH)


def perfect(level: int, total: int = 5_000_000) -> Answer:
    return Answer(level, made_up_game(level).round_id, 10_000_000, "engine-1", total)


def game_rows(
    player: str,
    level: int,
    orders: dict[int, Sequence[tuple[str, str, int]]] | None = None,
    problems: dict[int, str] | None = None,
) -> tuple[list[MoveRow], GameRow]:
    """All 29 days. A day that isn't in `orders` is a wait."""
    orders, problems = orders or {}, problems or {}
    moves: list[MoveRow] = []
    for day in range(1, 30):
        ours = orders.get(day, ())
        if not ours:
            moves.append(MoveRow(player, level, day, 0, None, "wait", 0, problems.get(day)))
        moves += [MoveRow(player, level, day, n, *o, None) for n, o in enumerate(ours, 1)]
    game = made_up_game(level)
    total = play_round(game, [[Order(*o) for o in orders.get(d, ())] for d in range(1, 30)])[-1]
    return moves, GameRow(player, level, game.round_id, total.total)


def all_games(levels: Sequence[int] = (1, 2)) -> tuple[list[MoveRow], list[GameRow]]:
    """Every player buys another number of A on day 1."""
    moves, games = [], []
    for level in levels:
        for number, player in enumerate(PLAYERS):
            ours, game = game_rows(player, level, {1: [("A", "buy", number + 1)]})
            moves += ours
            games.append(game)
    return moves, games


def right_results(moves: Sequence[MoveRow], games: Sequence[GameRow]) -> str:
    """The fingerprint of the results, as the rehearsal saves it."""
    levels = {game.level for game in games}
    rounds = {level: made_up_game(level) for level in levels}
    best = {level: perfect(level) for level in levels}
    return name_of(AI, result_tables(play_again(moves, games, rounds, best)))


def save_release(
    folder: Path, moves: Sequence[tuple], games: Sequence[tuple], engine: str = "engine-1"
) -> Path:
    draft = folder / f"draft-{random.randrange(10**9)}"
    draft.mkdir(parents=True)
    for name, columns, rows in (("moves", MOVE_COLUMNS, moves), ("games", GAME_COLUMNS, games)):
        with (draft / f"{name}.csv").open("w", newline="") as file:
            csv.writer(file, lineterminator="\n").writerows([columns, *rows])
    manifest = json.dumps({"engine": engine, "files": fingerprints(draft)}).encode()
    (draft / "manifest.json").write_bytes(manifest)
    return draft.rename(folder / sha256(manifest).hexdigest())


def show_prices(database: psycopg.Connection, levels: tuple[int, ...], other: int = 0) -> Live:
    """Make these prices live. `other` changes the last price of this level."""
    prices, answers = [], []
    for level in levels:
        game = made_up_game(level)
        for day, row in enumerate(game.prices, 1):
            for slot, cents in zip(SLOTS, row, strict=True):
                changed = cents + (level == other and day == 30)
                prices.append((level, slot, day, "2020-01-01", changed, 5))
        name = "f" * 64 if level == other else game.round_id
        answers.append((level, name, 10_000_000, "engine-1", 5_000_000))
    tables = {
        "levels": [(lv, "A", "AAA", "One", "2020-01-01", "2020-02-01") for lv in levels],
        "level_prices": prices,
        "level_clues": [(lv, "A", 1, 1, 1, 2, None, 1, "low") for lv in levels],
        "perfect_answers": answers,
        "perfect_orders": [(lv, 1, None, "wait", 0) for lv in levels],
    }
    return save(database, MARKET, tables, live_on(database, MARKET), lambda _: None)


def shown(database: psycopg.Connection) -> str | None:
    """What the game asks first."""
    row = database.execute("SELECT version FROM market.ai_shown").fetchone()
    return row[0] if row else None


def saved(database: psycopg.Connection, version: str | None) -> dict[str, list[tuple]]:
    return {name: read_rows(database, name, AI, version) for name in RESULT_COLUMNS}
