"""Do the tables of a copy fit together? Without a hole, and as the game could have saved them."""

from collections import defaultdict
from collections.abc import Iterable

from copy_cards import wrong_card

# In this order they can be filled again: a day needs its level, and a level needs its player.
TABLES = ("players", "level_starts", "days", "questions", "level_results")
DAYS = 29  # Day 30 has no orders, so it is not saved.
START_CASH = 1_000_000
# The rules from before the questions of the Joker
OLD_RULES = 1
# By rules. The same as in the app, but this job checks the app, so it has its own.
QUESTION_DAYS = {OLD_RULES: (), 2: (1, 11, 21), 3: (4, 11, 21), 4: (4, 11, 21)}
# From these rules on a level goes on after a wrong answer, until the last life is lost.
GOES_ON = 4
LIVES = 3

Tables = dict[str, list[dict]]
Level = tuple[str, int, int]


class BadCopyError(Exception):
    """This copy must not be used."""


def complete(tables: Tables) -> Tables:
    """An older copy has less. It gets what the app gave to its own old rows."""
    if tables.keys() | {"questions"} != {*TABLES}:
        raise BadCopyError(f"wrong tables: {', '.join(tables)}")
    starts = [
        {"rules": OLD_RULES, "rows": "ABCDE"} | row | {"step": row.get("step") or row["level"]}
        for row in tables["level_starts"]
    ]
    return {"questions": [], **tables, "level_starts": starts}


def count_days(copy: Tables) -> int:
    """Count the saved days. All tables must fit together, without a hole."""
    tables = complete(copy)
    days = defaultdict(list)
    for row in tables["days"]:
        days[_level(row)].append(row["day"])
    for (_, game, level), found in days.items():
        if sorted(found) != list(range(1, len(found) + 1)):
            raise BadCopyError(f"missing day in game {game}, level {level}: {sorted(found)}")
    starts = {_level(row): row for row in tables["level_starts"]}
    if not days.keys() <= starts.keys():
        raise BadCopyError("days of a level that was never started")
    if not {player for player, _, _ in starts} <= {row["player"] for row in tables["players"]}:
        raise BadCopyError("a level of an unknown player")
    results = {_level(row): row for row in tables["level_results"]}
    full = {level for level, found in days.items() if len(found) == DAYS}
    if not full <= results.keys() <= starts.keys():
        raise BadCopyError("the results do not fit to the levels")
    played = {level: len(days.get(level, [])) for level in starts}
    wrong = _check_questions(tables["questions"], starts, played, results)
    for level, result in results.items():
        _check_end(result, starts[level]["rules"], played[level], wrong=level in wrong)
    if wrong - results.keys():
        raise BadCopyError("a level is open without a life")
    _check_order(starts, results.keys())
    return len(tables["days"])


def _check_end(result: dict, rules: int, played: int, *, wrong: bool) -> None:
    """A level ends early by the danger line, always with a loss, or by a wrong answer."""
    name = f"game {result['game']}, level {result['level']}"
    if (result.get("passed") is None) != (rules == OLD_RULES):
        raise BadCopyError(f"{name} was judged by other rules")
    if (result.get("why") == "question") != wrong:
        raise BadCopyError(f"{name} does not fit to its answers")
    if rules > OLD_RULES and result.get("why") in (None, "bots") and played < DAYS:
        raise BadCopyError(f"{name} was judged before day 30")
    if played < DAYS and not wrong and (played == 0 or result["total"] >= START_CASH):
        raise BadCopyError(f"{name} has a result too early")


def _check_questions(
    questions: list[dict],
    starts: dict[Level, dict],
    played: dict[Level, int],
    results: dict[Level, dict],
) -> set[Level]:
    """The levels that ended by a wrong answer. Only the last question can be open.

    A level that fell below the danger line ended before the question of that day.
    """
    found = defaultdict(dict)
    for row in questions:
        found[_level(row)][row["day"]] = row
    if not found.keys() <= starts.keys():
        raise BadCopyError("a question of a level that was never started")
    lives = _lives_at_start(starts, found, results)
    wrong = set()
    for level, start in starts.items():
        asked = found.get(level, {})
        fallen = results.get(level, {}).get("why") == "danger"
        today = played[level] + (not fallen)
        days = QUESTION_DAYS.get(start["rules"])
        if days is None:
            raise BadCopyError(f"level {level[2]} has the unknown rules {start['rules']}")
        if sorted(asked) != [day for day in days if day <= today]:
            raise BadCopyError(f"level {level[2]} has questions on the days {sorted(asked)}")
        left = lives[level]
        for day, question in sorted(asked.items()):
            if problem := wrong_card(question):
                raise BadCopyError(f"the card of level {level[2]}, day {day} {problem}")
            left -= _is_wrong(question)
            if (question["given"] is None or left == 0) and day <= played[level]:
                raise BadCopyError(f"level {level[2]} went on after the question of day {day}")
        if left == 0:
            wrong.add(level)
    return wrong


def _is_wrong(question: dict) -> bool:
    return question["given"] not in (None, question["answer"])


def _lives_at_start(
    starts: dict[Level, dict], found: dict[Level, dict[int, dict]], results: dict[Level, dict]
) -> dict[Level, int]:
    """How many wrong answers a level can take. By older rules the first one ended it."""
    left = defaultdict(lambda: LIVES)
    lives = {}
    for level in sorted(starts, key=lambda one: starts[one]["step"]):
        game = level[:2]
        lives[level] = left[game] if starts[level]["rules"] >= GOES_ON else 1
        if lives[level] <= 0:
            raise BadCopyError(f"level {level[2]} was started without a life")
        left[game] -= sum(map(_is_wrong, found.get(level, {}).values()))
        left[game] -= results.get(level, {}).get("why") in ("danger", "bots")
    return lives


def _check_order(starts: dict[Level, dict], finished: Iterable[Level]) -> None:
    """Every level needs the end of the one before, and a new game the end of the old one.

    Only an open level of older rules can stay open: nobody can play it any more.
    """
    games = defaultdict(dict)
    for level, row in starts.items():
        games[row["player"], row["game"]][row["step"]] = level
    for (player, game), levels in games.items():
        if sorted(levels) != list(range(1, len(levels) + 1)):
            raise BadCopyError(f"missing level in game {game}: {sorted(levels)}")
        rules = {starts[level]["rules"] for level in levels.values()}
        if len(rules) > 1:
            raise BadCopyError(f"game {game} was played by two kinds of rules")
        for step in range(1, len(levels)):
            if levels[step] not in finished:
                raise BadCopyError(f"level {step + 1} was started before level {step} was finished")
        if game == 1:
            continue
        before = games.get((player, game - 1), {})
        last = before.get(len(before))
        if last is None or (last not in finished and starts[last]["rules"] >= max(rules)):
            raise BadCopyError(f"game {game} was started before game {game - 1} was over")


def _level(row: dict) -> Level:
    return row["player"], row["game"], row["level"]
