"""The public list of the bots' answers: one line for each answer, never a price or a text."""

import csv
import re
from collections import Counter
from collections.abc import Iterator
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest
from made_up import Service, made_up_level, moves, reply

from stock_players.play import answers_beside, play_level
from stock_players.players import PLAYERS, Player
from stock_players.proof import COLUMNS, proof
from stock_players.store import Store

PUBLIC = Path(__file__).parents[1] / "proof" / "bot_answers.csv"
SECRET = "Secret text of the AI, $123.45"
# Every column has one clear form. So a price, a text or a stock has no place to hide.
FORMS = {
    "bot": "ChatGPT|Claude|Grok|DeepSeek",
    "level": "[1-9][0-9]*",
    "day": "[1-9]|1[0-9]|2[0-9]",
    "model": "|".join(re.escape(m) for p in PLAYERS for m in (p.model, p.dated_model)),
    "company": "OpenAI|Anthropic|xAI|Fireworks",
    "answered_at": r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ",
    "seconds": r"\d+\.\d",
    "cost_dollars": r"0\.\d{6}",
    "usable": "yes|too long|refused|wrong form",
    "answer_id": r"gen-[0-9]+(-[A-Za-z0-9]+)?",
    "fingerprint": "[0-9a-f]{64}",
}


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    found = Store(answers_beside(tmp_path / "key"), {}, limit=1000, new=True)
    yield found
    found.close()


def body(player: Player, day: int) -> dict:
    content = "no form" if day == 3 else moves(("A", "buy", 1)).replace("Made up.", SECRET)
    names = {"model": player.dated_model, "provider": player.provider_name}
    return reply(content) | names | {"created": 1_798_182_870 + day}


def rows(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(text.splitlines()))


def right_form(found: list[dict[str, str]]) -> None:
    for row in found:
        assert row.keys() == FORMS.keys()
        for name, form in FORMS.items():
            assert re.fullmatch(form, row[name]), (name, row[name])


def test_every_answer_has_one_line_without_a_price_or_a_text(store: Store) -> None:
    for player in PLAYERS:
        service = Service(lambda day, player=player: body(player, day))
        with service.client() as client:
            play_level(made_up_level(1), player, client, "key", store)
    text = proof(store)
    found = rows(text)
    assert tuple(found[0]) == COLUMNS
    assert len(found) == 4 * 29
    right_form(found)
    assert "Secret" not in text
    assert "123.45" not in text
    assert Counter(row["usable"] for row in found) == {"yes": 4 * 28, "wrong form": 4}
    assert (found[0]["bot"], found[0]["day"], found[0]["cost_dollars"]) == (
        "ChatGPT",
        "1",
        "0.010000",
    )
    assert found[0]["answered_at"] == "2026-12-25T07:14:31Z"


def test_the_fingerprint_is_made_from_the_whole_reply(store: Store) -> None:
    number = store.asked({"player": "Grok", "level": 1, "day": 1}, Decimal(1))
    text = '{"id": "gen-7", "created": 1798182870, "model": "x-ai/grok-4.7", "provider": "xAI",'
    text += ' "choices": [{"finish_reason": "length", "message": {"content": "x"}}],'
    text += ' "usage": {"cost": 0.02}}'
    busy = store.asked({"player": "Grok", "level": 1, "day": 2}, Decimal(1))
    store.reply(busy, 429, '{"error": {"message": "busy"}}', 0.2)
    store.reply(number, 200, text, 12.34)
    [row] = rows(proof(store))  # A question that was not answered is no answer.
    assert row["fingerprint"] == sha256(text.encode()).hexdigest()
    assert (row["seconds"], row["usable"]) == ("12.3", "too long")


def test_the_public_list_is_complete() -> None:
    found = rows(PUBLIC.read_text())
    right_form(found)
    keys = [(row["bot"], int(row["level"]), int(row["day"])) for row in found]
    bots = [player.name for player in PLAYERS]
    wanted = [(b, lv, day) for lv in range(1, 11) for b in bots for day in range(1, 30)]
    assert keys == wanted
    for name in ("answer_id", "fingerprint"):
        assert len({row[name] for row in found}) == len(found) == 1_160


def test_the_documents_have_the_numbers_of_the_list() -> None:
    found = rows(PUBLIC.read_text())
    cost = sum(Decimal(row["cost_dollars"]) for row in found)
    unusable = sum(row["usable"] != "yes" for row in found)
    project = PUBLIC.parents[2]
    for file in (project / "README.md", project / "players" / "README.md"):
        text = file.read_text()
        for number in ("1,160", f"${cost:.2f}", f"{unusable} of 1,160"):
            assert number in text, (file.name, number)


def test_the_table_of_the_main_document_is_right() -> None:
    found = rows(PUBLIC.read_text())
    text = (PUBLIC.parents[2] / "README.md").read_text()
    for player in PLAYERS:
        own = [row for row in found if row["bot"] == player.name]
        cost = sum(Decimal(row["cost_dollars"]) for row in own)
        unusable = sum(row["usable"] != "yes" for row in own)
        [line] = [line for line in text.splitlines() if line.startswith(f"| {player.name} |")]
        assert line.endswith(f"| {len(own)} | {unusable} | ${cost:.2f} |")
    times = sorted(row["answered_at"] for row in found)
    assert f"from {times[0][11:16]} to {times[-1][11:16]} UTC" in text
    assert {time[:10] for time in times} == {"2026-12-25"}
