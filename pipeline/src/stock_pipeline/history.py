"""Every price of every stock in the game's database, for the long charts.

The levels have only the days that they need. The complete history is much bigger and the same for
many versions of the levels, so it is saved once, and every version of the prices points to it.
"""

import psycopg

from stock_pipeline.fingerprint import HISTORY, Rows, version_of
from stock_pipeline.shelf import GateError, Shelf, copy_rows, read_rows

TABLE = "price_history"
SHELF = Shelf({TABLE: HISTORY["silver"]}, versions="history_versions", live="history_of")

CREATE = """
CREATE TABLE IF NOT EXISTS market.history_versions (
    version text PRIMARY KEY,
    saved_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS market.price_history (
    version text NOT NULL REFERENCES market.history_versions,
    stock text NOT NULL, date date NOT NULL, cents integer NOT NULL, volume bigint NOT NULL,
    PRIMARY KEY (version, stock, date)
);
-- A level can be opened only if its prices are in here.
CREATE TABLE IF NOT EXISTS market.history_of (
    prices text PRIMARY KEY REFERENCES market.versions,
    history text NOT NULL REFERENCES market.history_versions
);
"""

LINK = """
INSERT INTO market.history_of (prices, history) VALUES (%s, %s)
ON CONFLICT (prices) DO UPDATE SET history = EXCLUDED.history
"""


def check_history(rows: Rows, approved: str) -> None:
    """`approved` is the fingerprint of the correct rows, calculated before by another program."""
    if version_of({"silver": rows}, HISTORY) != approved:
        raise GateError("this is not the approved history")


def save_history(connection: psycopg.Connection, rows: Rows, approved: str, prices: str) -> None:
    """Save the history once, and let this version of the prices use it. All or nothing."""
    check_history(rows, approved)
    try:
        with connection.transaction():
            question = "INSERT INTO market.history_versions VALUES (%s) ON CONFLICT DO NOTHING"
            if connection.execute(question, [approved]).rowcount:
                copy_rows(connection, TABLE, SHELF, approved, rows)
            check_history(read_rows(connection, TABLE, SHELF, approved), approved)
            connection.execute(LINK, [prices, approved])
    except psycopg.Error as problem:
        # The message of the database can have a whole row in it, with the price.
        raise GateError(f"the database refused: {type(problem).__name__}") from None
