"""The tables with the results of the AIs. The engine does the ranking, with exact numbers."""

from collections import Counter
from collections.abc import Sequence
from fractions import Fraction

from stock_engine.results import average_return_per_player, percent_return, places
from stock_engine.rounding import round_half_away

from stock_pipeline.ai_play import AGAINST_RULES, AIS, SIMPLE, UNUSABLE, PlayedGame
from stock_pipeline.perfect import START_CASH

# Money is in cents. `average` is the average return in hundredths of a percent, for display only.
# A win is the most money of the 4 AIs on one level. If more than one has it, it is a tie.
RESULT_COLUMNS = {
    "ai_days": ("level", "player", "day", "status", "problem", "cash", "total"),
    "ai_orders": ("level", "player", "day", "slot", "side", "shares"),
    "ai_results": ("level", "player", "round_id", "total"),
    "ai_leaderboard": (
        *("player", "place", "levels", "profit", "average", "wins", "ties"),
        *("too_long", "refused", "wrong_form", "against_rules"),
    ),
}

Rows = list[tuple]


def open_levels(games: Sequence[PlayedGame]) -> list[int]:
    """From level 1 up to the first level that is not finished by all players."""
    finished = Counter(game.level for game in games)
    levels = []
    while finished[len(levels) + 1] == len(AIS) + len(SIMPLE):
        levels.append(len(levels) + 1)
    return levels


def result_tables(games: Sequence[PlayedGame]) -> dict[str, Rows]:
    """Only open levels. Every player is there once per level, because `play_again` checked it."""
    levels = open_levels(games)
    ours = [game for game in games if game.level in levels]
    return {
        "ai_days": [
            (game.level, game.player, number, *day)
            for game in ours
            for number, day in enumerate(game.days, 1)
        ],
        "ai_orders": [(game.level, game.player, *order) for game in ours for order in game.orders],
        "ai_results": [(game.level, game.player, game.round_id, game.total) for game in ours],
        "ai_leaderboard": _leaderboard(ours, len(levels)) if levels else [],
    }


def _leaderboard(games: Sequence[PlayedGame], level_count: int) -> Rows:
    totals: dict[str, dict[str, int]] = {player: {} for player in (*AIS, *SIMPLE)}
    for game in games:
        totals[game.player][str(game.level)] = game.total
    averages = average_return_per_player(
        {
            player: {level: percent_return(total, START_CASH) for level, total in found.items()}
            for player, found in totals.items()
        }
    )
    place = places({player: averages[player] for player in AIS})
    wins, ties = _wins(totals)
    problems = Counter((game.player, day.problem) for game in games for day in game.days)
    return [
        (
            *(player, place.get(player), level_count),
            sum(totals[player].values()) - level_count * START_CASH,
            _hundredths(averages[player]),
            *(wins[player], ties[player]),
            *(problems[player, kind] for kind in (*UNUSABLE, AGAINST_RULES)),
        )
        for player in (*AIS, *SIMPLE)
    ]


def _wins(totals: dict[str, dict[str, int]]) -> tuple[Counter[str], Counter[str]]:
    wins, ties = Counter(), Counter()
    for level in totals[AIS[0]]:
        most = max(totals[player][level] for player in AIS)
        best = [player for player in AIS if totals[player][level] == most]
        (wins if len(best) == 1 else ties).update(best)
    return wins, ties


def _hundredths(percent: Fraction) -> int:
    return round_half_away(percent * 100)
