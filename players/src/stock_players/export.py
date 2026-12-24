"""Take the moves out of the saved answers, for Databricks: no prices, and no text of an AI.

python -m stock_players.export KEY_FOLDER RELEASES_FOLDER

It makes one folder with moves.csv, games.csv and a manifest, like the price files. Only finished
games are in it. It asks no AI anything.
"""

import csv
import io
import json
import sys
import tempfile
from collections.abc import Iterator, Sequence
from pathlib import Path

import httpx
from stock_engine.play import Order
from stock_pipeline.release import MANIFEST, fingerprint, fingerprints

from stock_players.answer import REFUSED, TOO_LONG, WRONG_FORM, read
from stock_players.levels import LAST_DAY, SLOTS, Level, read_levels
from stock_players.play import made_with, play_level
from stock_players.players import PLAYERS, Player
from stock_players.simple import Mover, nothing, play_simple, random_moves
from stock_players.store import Store

ROOT = Path(__file__).parents[3]
MOVES = ("player", "level", "day", "number", "slot", "side", "shares", "problem")
GAMES = ("player", "level", "round_id", "total")
PROBLEMS = {TOO_LONG: "too long", REFUSED: "refused", WRONG_FORM: "wrong form"}
SIMPLE = {"Do nothing": nothing, "Random": random_moves}

Day = tuple[Sequence[Order], str | None]


def export(levels: Sequence[Level], store: Store, engine: str, releases: Path) -> Path:
    """The name of the folder is the fingerprint of its manifest."""
    moves, games = [], []
    for level in levels:
        for name, days, total in _finished(level, store):
            games.append((name, level.number, level.game().round_id, total))
            for day, (orders, problem) in enumerate(days, 1):
                moves += [(name, level.number, day, *row) for row in _rows(orders, problem)]
    releases.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=releases) as parent:
        draft = Path(parent) / "draft"
        draft.mkdir()
        (draft / "moves.csv").write_bytes(_csv(MOVES, moves))
        (draft / "games.csv").write_bytes(_csv(GAMES, games))
        content = json.dumps({"engine": engine, "files": fingerprints(draft)}).encode()
        (draft / MANIFEST).write_bytes(content)
        folder = releases / fingerprint(content)
        if not folder.exists():
            draft.rename(folder)
    return folder


def _finished(level: Level, store: Store) -> Iterator[tuple[str, list[Day], int]]:
    for player in PLAYERS:
        saved = [store.answer((player.name, level.number, day)) for day in range(1, LAST_DAY)]
        if None in saved:
            continue
        answers = [read(attempt.judged.body) for attempt in saved]
        days = [(a.orders, PROBLEMS[a.unusable] if a.unusable else None) for a in answers]
        yield player.name, days, _total(level, player, store)
    for name, mover in SIMPLE.items():
        yield name, *_simple(level, mover)


def _total(level: Level, player: Player, store: Store) -> int:
    """The normal game with the saved answers, so it has all checks of the normal game."""

    def no_question(_: httpx.Request) -> httpx.Response:
        raise RuntimeError("an answer is missing")

    with httpx.Client(transport=httpx.MockTransport(no_question)) as client:
        return play_level(level, player, client, "", store)[-1].total


def _simple(level: Level, mover: Mover) -> tuple[list[Day], int]:
    results = play_simple(level, mover)
    before = [level.start(), *(result.portfolio for result in results)]
    days = [(mover(level, day, before[day - 1]), None) for day in range(1, LAST_DAY)]
    return days, results[-1].total


def _rows(orders: Sequence[Order], problem: str | None) -> list[tuple]:
    """A day without orders has one row too. A word that an AI invented becomes a question mark."""
    if not orders:
        return [(0, None, "wait", 0, problem)]
    return [
        (
            number,
            order.stock if order.stock in SLOTS else "?",
            order.side if order.side in ("buy", "sell") else "?",
            order.shares,
            problem,
        )
        for number, order in enumerate(orders, 1)
    ]


def _csv(columns: Sequence[str], rows: Sequence[tuple]) -> bytes:
    text = io.StringIO()
    csv.writer(text, lineterminator="\n").writerows([columns, *rows])
    return text.getvalue().encode()


def main(key: str, releases: str) -> None:
    levels, data = read_levels(Path(key), ROOT / "pipeline" / "approved.json")
    store = Store(Path(key).parent / "ai" / "answers.jsonl", made_with(data))
    try:
        played = {attempt.about["level"] for attempt in store.attempts}
        engine = (ROOT / "ENGINE_FINGERPRINT").read_text("utf-8").strip()
        ours = [level for level in levels if level.number in played]
        folder = export(ours, store, engine, Path(releases))
    finally:
        store.close()
    print(folder.name)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
