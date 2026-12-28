"""The public list of all answers of the bots: which model, when, how long, and what it cost.

python -m stock_players.proof KEY_FOLDER

It writes proof/bot_answers.csv. No price of a stock and no text of an AI is in it. The fingerprint
is made from the whole reply of the service, so nobody can change a saved reply later without
being noticed. It asks no AI anything.
"""

import csv
import io
import json
import sys
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from stock_players.answer import read
from stock_players.export import PROBLEMS, ROOT
from stock_players.levels import read_levels
from stock_players.play import answers_beside, made_with
from stock_players.players import PLAYERS
from stock_players.store import Attempt, Store

FILE = ROOT / "players" / "proof" / "bot_answers.csv"
COLUMNS = (
    *("bot", "level", "day", "model", "company", "answered_at", "seconds"),
    *("cost_dollars", "usable", "answer_id", "fingerprint"),
)


def proof(store: Store) -> str:
    order = [player.name for player in PLAYERS]
    marks = _fingerprints(store)
    found = [(a, marks[n]) for n, a in enumerate(store.attempts) if a.judged.kind == "complete"]
    found.sort(key=lambda one: (one[0].about["level"], order.index(one[0].about["player"])))
    text = io.StringIO()
    lines = csv.writer(text, lineterminator="\n")
    lines.writerow(COLUMNS)
    lines.writerows(_row(attempt, mark) for attempt, mark in found)
    return text.getvalue()


def _fingerprints(store: Store) -> dict[int, str]:
    """`store` has checked the file, and only keeps what it needs. So read the replies again."""
    lines = map(json.loads, store.files[0].read_text("utf-8").splitlines())
    return {
        line["number"]: sha256(line["text"].encode()).hexdigest()
        for line in lines
        if line["event"] == "reply"
    }


def _row(attempt: Attempt, mark: str) -> tuple:
    about, body = attempt.about, attempt.judged.body
    unusable = read(body).unusable
    return (
        *(about["player"], about["level"], about["day"]),
        *(body["model"], body["provider"]),
        datetime.fromtimestamp(int(body["created"]), UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        *(f"{attempt.seconds:.1f}", f"{attempt.judged.cost:.6f}"),
        PROBLEMS[unusable] if unusable else "yes",
        *(body["id"], mark),
    )


def main(key: str) -> None:
    _, data = read_levels(Path(key), ROOT / "pipeline" / "approved.json")
    store = Store(answers_beside(Path(key)), made_with(data))
    try:
        text = proof(store)
    finally:
        store.close()
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(text, "utf-8")
    print(f"{len(text.splitlines()) - 1} answers")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
