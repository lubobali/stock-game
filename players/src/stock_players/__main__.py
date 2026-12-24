"""python -m stock_players COMMAND KEY_FOLDER ...

check KEY                  Look through every text of every level.
new KEY                    Start the file for the answers: ai/answers.jsonl beside KEY.
first KEY LIMIT            One question for each AI: level 1, day 1. REAL MONEY.
play KEY FIRST LAST LIMIT  Let the AIs play these levels. REAL MONEY.
report KEY FIRST LAST      Show the saved results.
again KEY AI LEVEL DAY     A person looked at the bill: ask this open question again.
accept KEY AI LEVEL DAY    A person looked at the bill: this answer may cost more.

LIMIT is in dollars, for all answers together. The key is in OPENROUTER_API_KEY.
"""

import csv
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from functools import partial
from pathlib import Path

import httpx
from stock_engine.play import DayResult, Status

from stock_players import text
from stock_players.answer import UNUSABLE
from stock_players.ask import (
    KeyProblemError,
    ServiceDownError,
    UnknownChargeError,
    highest_cost,
    whole_request,
)
from stock_players.levels import LAST_DAY, Level, read_levels
from stock_players.play import made_with, play_level
from stock_players.players import PLAYERS, Player
from stock_players.simple import nothing, play_simple, random_moves
from stock_players.store import (
    Attempt,
    MoneyLimitError,
    StoppedError,
    Store,
    WrongAnswersError,
    money_limit,
)

# Only these messages are shown. Others could have a price in them.
OUR_ERRORS = (
    *(KeyProblemError, ServiceDownError, UnknownChargeError),
    *(MoneyLimitError, StoppedError, WrongAnswersError),
)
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
    """Only totals, counts and names of rules, never a price."""
    numbers = {level.number for level in levels}
    for player in PLAYERS:
        games = {level.number: _saved_days(level, player, store) for level in levels}
        ours = [
            attempt
            for attempt in store.attempts
            if attempt.about["player"] == player.name and attempt.about["level"] in numbers
        ]
        done = [attempt for attempt in ours if attempt.judged.kind == "complete"]
        cost = sum((attempt.judged.cost for attempt in ours), Decimal(0))
        seconds = sum(attempt.seconds for attempt in done) / max(1, len(done))
        print(f"{player.name}: {_totals(games)}")
        print(f"  {len(done)} answers, ${cost:.4f}, {seconds:.0f} s per answer, {_broken(games)}")
    for name, mover in (("Do nothing", nothing), ("Random", random_moves)):
        print(f"{name}: {_totals({lv.number: play_simple(lv, mover) for lv in levels})}")
    maybe = sum((a.judged.cost for a in store.attempts if a.judged.kind == "unknown"), Decimal(0))
    print(f"All answers together: ${store.spent():.4f}, of this ${maybe:.4f} is not sure")
    for name, level, day in store.unknown():
        print(f"OPEN: {name}, level {level}, day {day}. Look at the bill.")
    for name, level, day in store.too_expensive():
        print(f"TOO EXPENSIVE: {name}, level {level}, day {day}. Look at the bill.")


def show_first(level: Level, store: Store) -> None:
    """The first answer of each AI, for a person to look at before we ask more."""
    for player in PLAYERS:
        attempt = store.answer((player.name, level.number, 1))
        if attempt is None:
            print(f"{player.name}: no answer")
            continue
        body = attempt.judged.body
        days = _saved_days(level, player, store)
        what = _what_happened(days[0]) if days else "NOT USED, from another model or company"
        guess = "at most " if attempt.judged.cost == attempt.highest else ""
        print(
            f"{player.name}: {what}, {guess}${attempt.judged.cost:.4f}, {attempt.seconds:.0f} s, "
            f"from {body.get('model')} at {body.get('provider')}"
        )


def _what_happened(day: DayResult) -> str:
    if day.status is not Status.BROKEN:
        return day.status.value
    return f"PROBLEM, {day.reason if day.reason in UNUSABLE else 'orders against the rules'}"


def _saved_days(level: Level, player: Player, store: Store) -> list[DayResult]:
    """Play the saved days again. It ends before the first day that is missing or can't be used."""

    def no_question(_: httpx.Request) -> httpx.Response:
        raise RuntimeError("an answer is missing")

    last = 0
    while last < LAST_DAY - 1:
        attempt = store.answer((player.name, level.number, last + 1))
        if attempt is None or not player.is_from(attempt.judged.body):
            break
        last += 1
    with httpx.Client(transport=httpx.MockTransport(no_question)) as client:
        return play_level(level, player, client, "", store, last=last)


def _totals(games: dict[int, list[DayResult]]) -> str:
    return ", ".join(
        f"level {n} ${game[-1].total / 100:,.2f}"
        if len(game) == LAST_DAY
        else f"level {n} not complete, {len(game)} days"
        for n, game in games.items()
    )


def _broken(games: dict[int, list[DayResult]]) -> str:
    days = [day for game in games.values() for day in game if day.status is Status.BROKEN]
    unusable = Counter(day.reason for day in days if day.reason in UNUSABLE)
    parts = [f"{len(days) - unusable.total()} days with orders against the rules"]
    return ", ".join(parts + [f"{count} x {reason}" for reason, count in unusable.items()])


def check_before(levels: list[Level], chosen: list[Level], store: Store, last: int) -> None:
    """Everything that must be right before the next question may cost money."""
    if store.unknown() or store.too_expensive():
        raise UnknownChargeError("a person must look at the bill first, see the report")
    for player in PLAYERS:
        for level in levels:
            asked = max((a.about["day"] for a in _attempts(store, player, level)), default=0)
            days = _saved_days(level, player, store)
            if asked > len(days) and store.answer((player.name, level.number, asked)):
                raise WrongAnswersError(f"{player.name}, level {level.number}: look at the report")
            if level.number < chosen[0].number and len(days) != LAST_DAY:
                raise WrongAnswersError("the levels before are not complete")
            if last > 1 and level.number == 1 and not days:
                raise WrongAnswersError("ask the first questions with `first`")
    if last == 1:
        missing = [p for p in PLAYERS if not store.answer((p.name, chosen[0].number, 1))]
        question = text.question(chosen[0], 1, chosen[0].start())
        most = sum((highest_cost(p, whole_request(p, question)) for p in missing), Decimal(0))
        if missing and store.spent() + most > store.limit:
            raise MoneyLimitError(f"these questions can cost ${most:.2f}, the limit is too low")


def _attempts(store: Store, player: Player, level: Level) -> list[Attempt]:
    where = (player.name, level.number)
    return [a for a in store.attempts if (a.about["player"], a.about["level"]) == where]


def play(chosen: list[Level], store: Store, last: int = LAST_DAY - 1) -> list[str]:
    """All AIs answer the same day at the same time. The next day starts when all are done.

    So after a problem of one AI, the others finish only this day.
    """
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        sys.exit("OPENROUTER_API_KEY is missing.")

    def one(player: Player, level: Level, day: int) -> str | None:
        try:
            play_level(level, player, client, key, store, last=day)
        except Exception as problem:
            store.stopped = True
            words = str(problem) if isinstance(problem, OUR_ERRORS) else ""
            return f"{player.name}: {type(problem).__name__} {words}"
        return None

    with httpx.Client() as client, ThreadPoolExecutor(len(PLAYERS)) as pool:
        try:
            for level in chosen:
                for day in range(1, last + 1):
                    found = list(pool.map(partial(one, level=level, day=day), PLAYERS))
                    if any(found):
                        return [problem for problem in found if problem]
        except BaseException:
            store.stopped = True  # Ctrl-C: wait for the answers on the way, and save them.
            raise
    return []


# How many values each command needs after the folder
VALUES = {"check": 0, "new": 0, "first": 1, "play": 3, "report": 2, "again": 3, "accept": 3}


def main(command: str = "", key: str = "", *values: str) -> None:
    if not key or VALUES.get(command) != len(values):
        sys.exit(__doc__)
    limit = money_limit(values[-1]) if command in ("first", "play") else None
    levels, data = read_levels(Path(key), APPROVED)
    if command == "check":
        check(Path(key), levels)
        return
    file = Path(key).resolve().parent / "ai" / "answers.jsonl"
    store = Store(file, made_with(data), limit, new=command == "new")
    try:
        run(command, values, levels, store)
    except KeyboardInterrupt:
        raise  # Answers may still be on the way. The lock ends together with the program.
    except BaseException:
        store.close()
        raise
    store.close()


def run(command: str, values: tuple[str, ...], levels: list[Level], store: Store) -> None:
    if command in ("again", "accept"):
        where = (values[0], int(values[1]), int(values[2]))
        (store.ask_again if command == "again" else store.accept)(where)
    if command not in ("first", "play", "report"):
        return
    first, end = (1, 1) if command == "first" else (int(values[0]), int(values[1]))
    chosen = [level for level in levels if first <= level.number <= end]
    if not chosen or len(chosen) != end - first + 1:
        sys.exit("There are no such levels.")
    problems = []
    if command != "report":
        last = 1 if command == "first" else LAST_DAY - 1
        check_before(levels, chosen, store, last)
        print(f"Used before: ${store.spent():.4f}. Limit for everything: ${store.limit:.2f}.")
        problems = play(chosen, store, last)
        print("\n".join(problems) or "Every question has an answer.")
    if command == "first":
        show_first(chosen[0], store)
    report(chosen, store)
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main(*sys.argv[1:])
