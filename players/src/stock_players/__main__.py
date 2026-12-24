"""python -m stock_players COMMAND KEY_FOLDER ...

check KEY                       Look through every text of every level.
new KEY FILE                    Start a file for the answers.
first KEY FILE LIMIT            One question for each AI: level 1, day 1. REAL MONEY.
play KEY FILE FIRST LAST LIMIT  Let the AIs play these levels. REAL MONEY.
report KEY FILE FIRST LAST      Show the saved results.
again KEY FILE AI LEVEL DAY     A person looked at the bill: ask this open question again.

LIMIT is in dollars, for everything in FILE together. The key is in OPENROUTER_API_KEY.
"""

import csv
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import httpx
from stock_engine.play import DayResult, Status

from stock_players import text
from stock_players.answer import UNUSABLE
from stock_players.ask import UnknownChargeError
from stock_players.levels import LAST_DAY, Level, read_levels
from stock_players.play import made_with, play_level
from stock_players.players import PLAYERS, Player
from stock_players.simple import nothing, play_simple, random_moves
from stock_players.store import Store, money_limit

APPROVED = Path(__file__).parents[3] / "pipeline" / "approved.json"

DATE = re.compile(r"\b(19|20)\d\d-\d\d|\b(19|20)\d\d\b(?!\.)")


def secrets_in(whole: str, names: set[str]) -> list[str]:
    """Stock names, tickers and dates. A ticker of one letter can't be told from A to E."""
    long = sorted(re.escape(name) for name in names if len(name) > 1)
    found = re.findall(rf"\b(?:{'|'.join(long)})(?!\w)", whole) if long else []
    without_prices = re.sub(r"\d+\.\d\d", "", whole)
    return found + [match.group() for match in DATE.finditer(without_prices)]


def check(key: Path, levels: list[Level]) -> None:
    with (key / "levels.csv").open(encoding="utf-8", newline="") as lines:
        names = {row[column] for row in csv.DictReader(lines) for column in ("stock", "name")}
    problems = secrets_in(text.RULES, names)
    broken = 0
    for level in levels:
        for mover in (nothing, random_moves):
            portfolio = level.start()
            for day, result in enumerate(play_simple(level, mover), 1):
                broken += result.status is Status.BROKEN
                if day < LAST_DAY:
                    problems += secrets_in(text.question(level, day, portfolio), names)
                portfolio = result.portfolio
    print(f"{len(levels)} levels, {len(levels) * 2 * (LAST_DAY - 1)} texts, {text.version()}")
    print(f"names or dates found: {len(problems)}, broken moves: {broken}")
    if problems or broken:
        sys.exit(1)


def report(levels: list[Level], store: Store) -> None:
    """Only totals and counts, never a price."""
    numbers = {level.number for level in levels}
    for player in PLAYERS:
        games = {
            level.number: _saved_game(level, player, store)
            for level in levels
            if all(store.answer((player.name, level.number, day)) for day in range(1, LAST_DAY))
        }
        ours = [
            attempt
            for attempt in store.attempts
            if attempt.about["player"] == player.name and attempt.about["level"] in numbers
        ]
        done = [attempt for attempt in ours if attempt.judged.kind == "complete"]
        cost = sum((attempt.judged.cost for attempt in ours), Decimal(0))
        seconds = sum(attempt.seconds for attempt in done) / max(1, len(done))
        print(f"{player.name}: {_totals(games)}")
        print(f"  {len(done)} answers, ${cost:.2f}, {seconds:.0f} s per answer, {_broken(games)}")
    for name, mover in (("Do nothing", nothing), ("Random", random_moves)):
        print(f"{name}: {_totals({lv.number: play_simple(lv, mover) for lv in levels})}")
    maybe = sum((attempt.judged.cost for attempt in store.unknown().values()), Decimal(0))
    print(f"Everything in this file: ${store.spent():.2f}, of this ${maybe:.2f} is not sure")
    for name, level, day in store.unknown():
        print(f"OPEN: {name}, level {level}, day {day}. Look at the bill.")


def _saved_game(level: Level, player: Player, store: Store) -> list[DayResult]:
    def no_question(_: httpx.Request) -> httpx.Response:
        raise RuntimeError("an answer is missing")

    with httpx.Client(transport=httpx.MockTransport(no_question)) as client:
        return play_level(level, player, client, "", store)


def _totals(games: dict[int, list[DayResult]]) -> str:
    totals = (f"level {n} ${game[-1].total / 100:,.2f}" for n, game in games.items())
    return ", ".join(totals) or "no complete level"


def _broken(games: dict[int, list[DayResult]]) -> str:
    days = [day for game in games.values() for day in game if day.status is Status.BROKEN]
    unusable = Counter(day.reason for day in days if day.reason in UNUSABLE)
    parts = [f"{len(days) - unusable.total()} days with orders against the rules"]
    return ", ".join(parts + [f"{count} x {reason}" for reason, count in unusable.items()])


def play(levels: list[Level], store: Store, last: int = LAST_DAY - 1) -> list[str]:
    """Each AI plays one level after the other. The first problem stops all AIs."""
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        sys.exit("OPENROUTER_API_KEY is missing.")
    if store.unknown():
        raise UnknownChargeError("there are open questions, see the report")

    def one(player: Player) -> str | None:
        try:
            for level in levels:
                play_level(level, player, client, key, store, last=last)
        except Exception as problem:
            store.stopped = True
            return f"{player.name}: {type(problem).__name__}: {problem}"
        return None

    with httpx.Client() as client, ThreadPoolExecutor(len(PLAYERS)) as pool:
        try:
            return [problem for problem in pool.map(one, PLAYERS) if problem]
        except BaseException:
            store.stopped = True  # Ctrl-C: wait for the answers on the way, and save them.
            raise


def main(command: str, key: str, *rest: str) -> None:
    levels, data = read_levels(Path(key), APPROVED)
    if command == "check":
        check(Path(key), levels)
        return
    if command not in ("new", "first", "play", "report", "again"):
        sys.exit(__doc__)
    file, *rest = rest
    limit = money_limit(rest[-1]) if command in ("first", "play") else None
    store = Store(Path(file), made_with(data), limit, new=command == "new")
    try:
        problems = []
        if command == "again":
            store.ask_again((rest[0], int(rest[1]), int(rest[2])))
        elif command != "new":
            first, last = (1, 1) if command == "first" else (int(rest[0]), int(rest[1]))
            chosen = [level for level in levels if first <= level.number <= last]
            if len(chosen) != last - first + 1 or not chosen:
                sys.exit("There are no such levels.")
            if command != "report":
                problems = play(chosen, store, 1 if command == "first" else LAST_DAY - 1)
            print("\n".join(problems) or "No problems.")
            report(chosen, store)
        if problems:
            sys.exit(1)
    finally:
        store.close()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
