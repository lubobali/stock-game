from collections.abc import Callable
from pathlib import Path

import pytest
from ai_games import all_games, game_rows, made_up_game, perfect, save_release

from stock_pipeline.ai_play import GameRow, MoveRow, WrongMovesError, play_again, read_games

GAMES = {level: made_up_game(level) for level in (1, 2)}
BEST = {level: perfect(level) for level in (1, 2)}

Rows = tuple[list[MoveRow], list[GameRow]]


def in_memory(folder: Path) -> dict[str, bytes]:
    return {name: (folder / name).read_bytes() for name in ("moves.csv", "games.csv")}


def test_the_files_are_read_exactly(tmp_path: Path) -> None:
    moves, games = all_games()
    assert read_games(in_memory(save_release(tmp_path, moves, games))) == (moves, games)


@pytest.mark.parametrize("text", ["", "1.5", "x", "987654 dollars"])
def test_a_value_that_is_not_a_number_stops_without_showing_it(tmp_path: Path, text: str) -> None:
    moves, games = all_games()
    folder = save_release(tmp_path, moves, [games[0]._replace(total=text), *games[1:]])
    with pytest.raises(WrongMovesError, match=r"games\.csv, line 2") as problem:
        read_games(in_memory(folder))
    assert "987654" not in str(problem.value)


def test_other_columns_stop(tmp_path: Path) -> None:
    folder = save_release(tmp_path, *all_games())
    text = (folder / "moves.csv").read_text()
    (folder / "moves.csv").write_text(text.replace("slot,side", "side,slot", 1))
    with pytest.raises(WrongMovesError, match="columns"):
        read_games(in_memory(folder))


def test_an_unknown_level_stops_without_showing_its_number() -> None:
    moves, game = game_rows("Claude", 1)
    moves = [move._replace(level=987_654) for move in moves]
    with pytest.raises(WrongMovesError, match="doesn't have a level") as problem:
        play_again(moves, [game._replace(level=987_654)], GAMES, BEST)
    assert "987654" not in str(problem.value)


def test_every_day_is_played_by_the_rules() -> None:
    orders = {
        1: [("A", "buy", 10)],  # 11.00 each
        2: [("A", "sell", 4), ("C", "buy", 2)],  # 12.00 and 5.00
        3: [("A", "sell", 7)],  # Only 6 are left
        5: [("?", "buy", 1)],
    }
    moves, game = game_rows("Claude", 1, orders, {4: "too long"})
    (played,) = play_again(moves, [game], GAMES, BEST)
    assert (played.player, played.level, played.total) == ("Claude", 1, game.total)
    days = [(day.status, day.problem, day.cash, day.total) for day in played.days[:6]]
    assert days == [
        ("played", None, 989_000, 1_000_000),
        ("played", None, 992_800, 1_001_000),
        ("broken", "against the rules", 992_800, 1_001_600),
        ("broken", "too long", 992_800, 1_002_200),
        ("broken", "against the rules", 992_800, 1_002_800),
        ("waited", None, 992_800, 1_003_400),
    ]
    assert len(played.days) == 30
    # Only orders that really happened, so nobody sees a trade that was refused.
    assert [(day, *order) for day, *order in played.orders] == [
        (1, "A", "buy", 10),
        (2, "A", "sell", 4),
        (2, "C", "buy", 2),
    ]


def change(name: str, value: object) -> Callable[[Rows], None]:
    def damage(rows: Rows) -> None:
        rows[0][0] = rows[0][0]._replace(**{name: value})

    return damage


def change_game(name: str, value: object) -> Callable[[Rows], None]:
    def damage(rows: Rows) -> None:
        rows[1][0] = rows[1][0]._replace(**{name: value})

    return damage


DAMAGE = {
    "a day is missing": lambda rows: rows[0].pop(5),
    "the last day is missing": lambda rows: rows[0].pop(28),
    "a day is there twice": lambda rows: rows[0].append(rows[0][5]),
    "a wait beside an order": lambda rows: rows[0].append(rows[0][5]._replace(day=1)),
    "an order beside a wait": lambda rows: rows[0].append(rows[0][0]._replace(day=6)),
    "an order number is missing": change("number", 2),
    "orders on day 30": lambda rows: rows[0].append(rows[0][0]._replace(day=30)),
    "a day 0": lambda rows: rows[0].append(rows[0][0]._replace(day=0)),
    "other shares": change("shares", 2),
    "another stock": change("slot", "B"),
    "a wait with shares": lambda rows: rows[0].append(rows[0].pop(5)._replace(shares=3)),
    "a problem with an order": change("problem", "too long"),
    "an unknown problem": lambda rows: rows[0].append(rows[0].pop(5)._replace(problem="hello")),
    "an unknown side": change("side", "hold"),
    "an unknown stock": change("slot", "Apple"),
    "another total": change_game("total", 1_000_001),
    "other prices": change_game("round_id", "f" * 64),
    "a level that we don't have": change_game("level", 3),
    "an unknown player": change_game("player", "Bob"),
    "a game is missing": lambda rows: rows[1].pop(0),
    "a game is there twice": lambda rows: rows[1].append(rows[1][0]),
    "the moves are missing": lambda rows: rows[0].__delitem__(slice(0, 29)),
}


@pytest.mark.parametrize("damage", DAMAGE.values(), ids=DAMAGE.keys())
def test_damaged_games_stop(damage: Callable[[Rows], object]) -> None:
    rows = all_games()
    assert play_again(*rows, GAMES, BEST)
    damage(rows)
    with pytest.raises(WrongMovesError):
        play_again(*rows, GAMES, BEST)


def test_nobody_can_be_better_than_the_perfect_answer() -> None:
    moves, game = game_rows("Claude", 1, {1: [("A", "buy", 10)]})
    equal = {1: perfect(1, game.total)}
    assert play_again(moves, [game], GAMES, equal)
    with pytest.raises(WrongMovesError, match="better than the perfect answer"):
        play_again(moves, [game], GAMES, {1: perfect(1, game.total - 1)})


def test_the_perfect_answer_must_be_for_the_same_prices() -> None:
    moves, game = game_rows("Claude", 1)
    with pytest.raises(WrongMovesError, match="other prices"):
        play_again(moves, [game], GAMES, {1: perfect(1)._replace(round_id="old")})


def test_a_complete_game_of_an_unknown_player_stops() -> None:
    moves, game = game_rows("Bob", 1)
    with pytest.raises(WrongMovesError, match="unknown player") as problem:
        play_again(moves, [game], GAMES, BEST)
    assert "Bob" not in str(problem.value)


@pytest.mark.parametrize("order", [("Apple", "buy", 1), ("A", "hold", 1), (None, "buy", 1)])
def test_an_unknown_word_stops_although_the_total_is_right(order: tuple) -> None:
    """The engine would ignore it, but this word can't come from our own export."""
    moves, game = game_rows("Claude", 1, {3: [order]})
    with pytest.raises(WrongMovesError, match="day 3: an unknown order"):
        play_again(moves, [game], GAMES, BEST)
