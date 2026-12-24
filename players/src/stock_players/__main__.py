"""python -m stock_players COMMAND

check KEY_FOLDER                      Look through every text of every level. Costs nothing.
play KEY_FOLDER FILE FIRST LAST LIMIT Let the AIs play these levels. This costs real money, and
                                      never more than LIMIT dollars. It needs OPENROUTER_API_KEY.
report KEY_FOLDER FILE FIRST LAST     Show the saved results. Costs nothing.
"""

import csv
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from stock_engine.play import DayResult, Status

from stock_players import text
from stock_players.ask import Money
from stock_players.levels import LAST_DAY, Level, read_levels
from stock_players.play import play_level
from stock_players.players import PLAYERS, Player
from stock_players.simple import nothing, play_simple, random_moves
from stock_players.store import Store

DATE = re.compile(r"\b(19|20)\d\d-\d\d|\b(19|20)\d\d\b(?!\.)")


def secrets_in(whole: str, names: set[str]) -> list[str]:
    """Stock names, tickers and dates. A ticker of one letter can't be told from A to E."""
    found = [n for n in names if len(n) > 1 and re.search(rf"\b{re.escape(n)}\b", whole)]
    without_prices = re.sub(r"\d+\.\d\d", "", whole)
    return found + [match.group() for match in DATE.finditer(without_prices)]


def check(key: Path) -> None:
    with (key / "levels.csv").open(encoding="utf-8", newline="") as lines:
        rows = list(csv.DictReader(lines))
    names = {row[column] for row in rows for column in ("stock", "name")}
    levels = read_levels(key, range(1, max(int(row["level"]) for row in rows) + 1))
    texts = broken = 0
    problems: list[str] = secrets_in(text.RULES, names)
    for level in levels:
        for mover in (nothing, random_moves):
            portfolio = level.start()
            for day, result in enumerate(play_simple(level, mover), 1):
                broken += result.status is Status.BROKEN
                if day < LAST_DAY:
                    problems += secrets_in(text.question(level, day, portfolio), names)
                    texts += 1
                portfolio = result.portfolio
    print(f"{len(levels)} levels, {texts} texts, version {text.version()}")
    print(f"names or dates found: {len(problems)}, broken moves: {broken}")
    if problems or broken:
        sys.exit(1)


def report(levels: list[Level], store: Store) -> None:
    """Only totals and counts, never a price."""

    def no_question(_: httpx.Request) -> httpx.Response:
        raise RuntimeError("an answer is missing")

    client = httpx.Client(transport=httpx.MockTransport(no_question))
    for player in PLAYERS:
        done = [
            level
            for level in levels
            if all((player.name, level.number, day) in store.answers for day in range(1, LAST_DAY))
        ]
        games = [play_level(level, player, client, "", store, Money(0)) for level in done]
        rows = [row for (name, *_), row in store.answers.items() if name == player.name]
        cost, seconds = sum(row["cost"] for row in rows), sum(row["seconds"] for row in rows)
        print(
            f"{player.name}: {len(done)} levels, {_totals(games)}, broken days "
            f"{sum(day.status is Status.BROKEN for game in games for day in game)}, "
            f"{len(rows)} answers, ${cost:.2f}, {seconds / max(1, len(rows)):.0f} s per answer"
        )
    for name, mover in (("Do nothing", nothing), ("Random", random_moves)):
        print(f"{name}: {_totals([play_simple(level, mover) for level in levels])}")
    print(f"Everything together, with failed questions: ${store.spent():.2f}")


def _totals(games: list[list[DayResult]]) -> str:
    return " ".join(f"${game[-1].total / 100:,.2f}" for game in games) or "no complete level"


def play(levels: list[Level], store: Store, limit: float) -> None:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        sys.exit("OPENROUTER_API_KEY is missing.")
    money = Money(limit, store.spent())
    games = [(level, player) for level in levels for player in PLAYERS]

    def one(game: tuple[Level, Player]) -> str | None:
        level, player = game
        try:
            play_level(level, player, client, key, store, money)
        except Exception as problem:
            return f"{player.name}, level {level.number}: {type(problem).__name__}: {problem}"
        return None

    with httpx.Client() as client, ThreadPoolExecutor(len(PLAYERS) * 3) as pool:
        problems = [problem for problem in pool.map(one, games) if problem]
    print("\n".join(problems) or "All levels are complete.")
    report(levels, store)
    if problems:
        sys.exit(1)


def main(command: str, key: str, *rest: str) -> None:
    if command == "check":
        check(Path(key))
        return
    file, first, last, *limit = rest
    levels, store = read_levels(Path(key), range(int(first), int(last) + 1)), Store(Path(file))
    if command == "play":
        play(levels, store, float(limit[0]))
    elif command == "report":
        report(levels, store)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
