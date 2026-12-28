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
QUESTION_DAYS = {OLD_RULES: (), 2: (1, 11, 21), 3: (4, 11, 21)}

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
    fallen = {level for level, row in results.items() if row.get("why") == "danger"}
    wrong = _check_questions(tables["questions"], starts, played, fallen)
    for level, result in results.items():
        _check_end(result, starts[level]["rules"], played[level], wrong=level in wrong)
    if wrong - results.keys():
        raise BadCopyError("a level goes on after a wrong answer")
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
    fallen: set[Level],
) -> set[Level]:
    """The levels with a wrong answer. Only the last question of a level can be wrong or open.

    A level that has `fallen` below the danger line ended before the question of that day.
    """
    found = defaultdict(dict)
    for row in questions:
        found[_level(row)][row["day"]] = row
    if not found.keys() <= starts.keys():
        raise BadCopyError("a question of a level that was never started")
    wrong = set()
    for level, start in starts.items():
        asked = found.get(level, {})
        today = played[level] + (level not in fallen)
        days = QUESTION_DAYS.get(start["rules"])
        if days is None:
            raise BadCopyError(f"level {level[2]} has the unknown rules {start['rules']}")
        if sorted(asked) != [day for day in days if day <= today]:
            raise BadCopyError(f"level {level[2]} has questions on the days {sorted(asked)}")
        for day, question in asked.items():
            if problem := wrong_card(question):
                raise BadCopyError(f"the card of level {level[2]}, day {day} {problem}")
            right = question["given"] == question["answer"]
            if not right and day <= played[level]:
                raise BadCopyError(f"level {level[2]} went on without the answer of day {day}")
            if not right and question["given"] is not None:
                wrong.add(level)
    return wrong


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
