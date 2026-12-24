import pytest
from ai_games import made_up_game

from stock_pipeline.ai_play import AIS, SIMPLE, PlayedDay, PlayedGame
from stock_pipeline.ai_results import RESULT_COLUMNS, open_levels, result_tables

A, B, C, D = AIS


def game(player: str, level: int, total: int, problems: tuple[str, ...] = ()) -> PlayedGame:
    days = [PlayedDay("broken", problem, 5, 6) for problem in problems]
    days += [PlayedDay("waited", None, 5, 6)] * (30 - len(days))
    orders = [(1, "A", "buy", 3)]
    return PlayedGame(player, level, made_up_game(level).round_id, total, tuple(days), orders)


def level(number: int, *totals: int) -> list[PlayedGame]:
    """The totals of the 4 AIs, then of the 2 simple players."""
    everybody = zip((*AIS, *SIMPLE), (*totals, 1_000_000, 900_000), strict=True)
    return [game(player, number, total) for player, total in everybody]


def leaderboard(games: list[PlayedGame]) -> dict[str, dict]:
    columns = RESULT_COLUMNS["ai_leaderboard"]
    rows = result_tables(games)["ai_leaderboard"]
    return {row[0]: dict(zip(columns, row, strict=True)) for row in rows}


def test_a_level_opens_only_after_all_players_and_all_levels_before() -> None:
    complete = [*level(1, 1, 2, 3, 4), *level(2, 1, 2, 3, 4), *level(3, 1, 2, 3, 4)]
    assert open_levels(complete) == [1, 2, 3]
    for number, still_open in ((1, []), (2, [1]), (3, [1, 2])):
        for player in (*AIS, *SIMPLE):
            games = [g for g in complete if (g.player, g.level) != (player, number)]
            assert open_levels(games) == still_open


def test_only_open_levels_are_in_the_results() -> None:
    games = [*level(1, 1, 2, 3, 4), *level(3, 9, 9, 9, 9)]
    tables = result_tables(games)
    for name in ("ai_days", "ai_orders", "ai_results"):
        assert {row[0] for row in tables[name]} == {1}, name
    assert leaderboard(games)[A]["levels"] == 1
    assert len(tables["ai_days"]) == 6 * 30
    assert len(tables["ai_orders"]) == 6
    assert len(tables["ai_results"]) == 6


def test_no_open_level_gives_empty_tables() -> None:
    assert result_tables(level(2, 1, 2, 3, 4)) == {name: [] for name in RESULT_COLUMNS}


def test_the_leaderboard_by_hand() -> None:
    games = [
        *level(1, 1_100_000, 1_100_000, 950_000, 1_000_000),  # A and B are equal
        *level(2, 1_000_001, 900_000, 1_000_000, 1_000_000),  # A alone
        *level(3, 1_000_000, 1_200_000, 1_000_000, 1_000_000),  # B alone
    ]
    found = leaderboard(games)
    # (100,000 + 1 + 0) cents of 3 x 1,000,000 = 3.3333...%
    assert (found[A]["profit"], found[A]["average"]) == (100_001, 333)
    assert (found[B]["profit"], found[B]["average"]) == (200_000, 667)
    assert (found[C]["profit"], found[C]["average"]) == (-50_000, -167)
    assert (found[D]["profit"], found[D]["average"]) == (0, 0)
    wins = {name: (row["wins"], row["ties"], row["place"]) for name, row in found.items()}
    assert wins == {
        A: (1, 1, 2),
        B: (1, 1, 1),
        C: (0, 0, 4),
        D: (0, 0, 3),
        "Do nothing": (0, 0, None),
        "Random": (0, 0, None),
    }
    assert (found["Random"]["profit"], found["Random"]["average"]) == (-300_000, -1000)


def test_a_place_is_decided_before_rounding() -> None:
    found = leaderboard(level(1, 1_000_001, 1_000_002, 1_000_000, 1_000_000))
    assert [found[p]["average"] for p in AIS] == [0, 0, 0, 0]
    assert [found[p]["place"] for p in AIS] == [2, 1, 3, 3]


def test_mistakes_are_counted_by_kind() -> None:
    games = level(1, 1, 2, 3, 4)
    games[0] = game(A, 1, 1, ("too long", "too long", "refused", "against the rules"))
    games[1] = game(B, 1, 2, ("wrong form",))
    found = leaderboard(games)
    names = ("too_long", "refused", "wrong_form", "against_rules")
    assert [found[A][name] for name in names] == [2, 1, 0, 1]
    assert [found[B][name] for name in names] == [0, 0, 1, 0]
    assert [found[C][name] for name in names] == [0, 0, 0, 0]


@pytest.mark.parametrize("name", RESULT_COLUMNS)
def test_every_row_has_every_column(name: str) -> None:
    rows = result_tables(level(1, 1, 2, 3, 4))[name]
    assert rows
    assert {len(row) for row in rows} == {len(RESULT_COLUMNS[name])}


def test_the_best_ai_wins_the_level_although_doing_nothing_was_better() -> None:
    found = leaderboard(level(1, 990_000, 980_000, 970_000, 960_000))
    assert [found[p]["wins"] for p in (*AIS, *SIMPLE)] == [1, 0, 0, 0, 0, 0]
    assert found["Do nothing"]["average"] > found[A]["average"]
