import csv
import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from made_up import Service, made_up_level, moves, reply
from stock_engine.play import Order, play_round
from stock_pipeline.release import MANIFEST, check_folder

from stock_players.export import export, main
from stock_players.play import answers_beside, play_level
from stock_players.players import PLAYERS, Player
from stock_players.store import InUseError, Store

LEVELS = [made_up_level(1), made_up_level(2)]
SECRET = "Secret text of the AI"


def body(player: Player, content: str, finish: str = "stop") -> dict:
    names = {"model": player.dated_model, "provider": player.provider_name}
    return reply(content, finish=finish) | names


def buys_one(player: Player, _: int) -> dict:
    return body(player, moves(("A", "buy", 1)).replace("Made up.", SECRET))


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    found = Store(answers_beside(tmp_path / "key"), {}, limit=1000, new=True)
    yield found
    found.close()


def play(
    store: Store, answer: Callable[[Player, int], dict] = buys_one, last: dict | None = None
) -> None:
    for level in LEVELS:
        for player in PLAYERS:
            days = (last or {}).get((player.name, level.number), 29)
            service = Service(lambda day, player=player: answer(player, day))
            with service.client() as client:
                play_level(level, player, client, "key", store, last=days)


def read(folder: Path, name: str) -> list[dict[str, str]]:
    with (folder / f"{name}.csv").open(newline="") as lines:
        return list(csv.DictReader(lines))


def test_the_files_have_every_day_and_the_same_totals(store: Store, tmp_path: Path) -> None:
    play(store)
    folder = export(LEVELS, store, "engine-1", tmp_path / "out")
    assert check_folder(folder, folder.name) == "engine-1"
    games = read(folder, "games")
    names = {*(player.name for player in PLAYERS), "Do nothing", "Random"}
    assert {(g["player"], g["level"]) for g in games} == {(n, lv) for n in names for lv in "12"}
    found = read(folder, "moves")
    for game in games:
        level = LEVELS[int(game["level"]) - 1]
        days: list[list[Order]] = [[] for _ in range(29)]
        ours = [m for m in found if (m["player"], m["level"]) == (game["player"], game["level"])]
        assert {int(move["day"]) for move in ours} == set(range(1, 30))
        for move in ours:
            if move["side"] != "wait":
                order = Order(move["slot"], move["side"], int(move["shares"]))
                days[int(move["day"]) - 1].append(order)
        assert play_round(level.game(), days)[-1].total == int(game["total"])
        assert game["round_id"] == level.game().round_id


def test_no_price_and_no_text_of_an_ai_is_in_the_files(store: Store, tmp_path: Path) -> None:
    def answer(player: Player, day: int) -> dict:
        orders = {1: ("Secret stock", "buy", 1), 2: ("A", "Secret side", 1)}
        return body(player, moves(orders.get(day, ("A", "buy", 10**9))).replace("Made up.", SECRET))

    play(store, answer)
    folder = export(LEVELS, store, "engine-1", tmp_path / "out")
    assert {file.name for file in folder.iterdir()} == {"moves.csv", "games.csv", MANIFEST}
    assert "Secret" not in "".join(file.read_text() for file in folder.iterdir())
    found = read(folder, "moves")
    assert list(found[0]) == [
        "player",
        "level",
        "day",
        "number",
        "slot",
        "side",
        "shares",
        "problem",
    ]
    words = {move[name] for move in found for name in ("slot", "side", "problem")}
    assert words <= {"", *"ABCDE", "?", "buy", "sell", "wait"}
    # The reason of the engine has the missing cents in it, so only the orders are here.
    broken = [m for m in found if (m["player"], m["level"], m["day"]) == ("Claude", "1", "3")]
    assert [(m["slot"], m["side"], m["shares"], m["problem"]) for m in broken] == [
        ("A", "buy", "1000000000", "")
    ]


def test_an_answer_that_cannot_be_used_has_its_reason(store: Store, tmp_path: Path) -> None:
    def answer(player: Player, day: int) -> dict:
        special = {
            1: body(player, moves(("A", "buy", 1)), "length"),
            2: body(player, moves(("A", "buy", 1)), "content_filter"),
            3: body(player, "no form"),
            4: body(player, moves()),
        }
        return special.get(day) or buys_one(player, day)

    play(store, answer)
    found = read(export(LEVELS, store, "e", tmp_path / "out"), "moves")
    first = [m for m in found if (m["player"], m["level"]) == ("Grok", "2")][:4]
    assert [m["problem"] for m in first] == ["too long", "refused", "wrong form", ""]
    assert {(m["number"], m["slot"], m["side"], m["shares"]) for m in first} == {
        ("0", "", "wait", "0")
    }


def test_an_unfinished_game_is_left_out(store: Store, tmp_path: Path) -> None:
    play(store, last={("Grok", 2): 28})
    folder = export(LEVELS, store, "e", tmp_path / "out")
    for name in ("games", "moves"):
        games = {(row["player"], row["level"]) for row in read(folder, name)}
        assert ("Grok", "2") not in games
        assert {("Grok", "1"), ("Claude", "2")} <= games


def test_the_same_answers_give_the_same_release(store: Store, tmp_path: Path) -> None:
    play(store)
    first = export(LEVELS, store, "e", tmp_path / "out")
    assert export(LEVELS, store, "e", tmp_path / "out") == first
    assert export(LEVELS, store, "e", tmp_path / "other").name == first.name
    assert [folder.name for folder in (tmp_path / "out").iterdir()] == [first.name]
    manifest = json.loads((first / MANIFEST).read_text())
    assert manifest["files"].keys() == {"moves.csv", "games.csv"}


def test_nothing_is_written_while_the_ais_still_play(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("stock_players.export.read_levels", lambda *_: (LEVELS, "data"))
    monkeypatch.setattr("stock_players.export.made_with", lambda _: {})
    (tmp_path / "key").mkdir()
    with pytest.raises(InUseError):
        main(str(tmp_path / "key"), str(tmp_path / "out"))
    play(store)
    store.close()
    main(str(tmp_path / "key"), str(tmp_path / "out"))
    assert len(list((tmp_path / "out").iterdir())) == 1
