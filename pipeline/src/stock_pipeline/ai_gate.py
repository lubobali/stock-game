"""The gate for the results of the AIs. They belong to the prices that the game shows now."""

from collections.abc import Collection

import psycopg
from stock_engine.game_round import GameRound

from stock_pipeline.ai_results import RESULT_COLUMNS
from stock_pipeline.fingerprint import Tables
from stock_pipeline.perfect import Answer, PriceRow, game_rounds
from stock_pipeline.publish import MARKET
from stock_pipeline.shelf import GateError, Live, Shelf, live_on, name_of, save

AI = Shelf(RESULT_COLUMNS, versions="ai_versions", live="ai_live")

CREATE = """
CREATE TABLE IF NOT EXISTS market.ai_versions (
    version text PRIMARY KEY,
    saved_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS market.ai_live (
    only_row boolean PRIMARY KEY DEFAULT true CHECK (only_row),
    version text REFERENCES market.ai_versions,
    changes bigint NOT NULL DEFAULT 0
);
INSERT INTO market.ai_live (version) VALUES (NULL) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS market.ai_days (
    version text NOT NULL REFERENCES market.ai_versions,
    level integer NOT NULL, player text NOT NULL, day integer NOT NULL,
    status text NOT NULL, problem text, cash integer NOT NULL, total integer NOT NULL,
    PRIMARY KEY (version, level, player, day)
);
CREATE TABLE IF NOT EXISTS market.ai_orders (
    version text NOT NULL REFERENCES market.ai_versions,
    level integer NOT NULL, player text NOT NULL, day integer NOT NULL,
    slot text NOT NULL, side text NOT NULL, shares integer NOT NULL,
    PRIMARY KEY (version, level, player, day, slot)
);
CREATE TABLE IF NOT EXISTS market.ai_results (
    version text NOT NULL REFERENCES market.ai_versions,
    level integer NOT NULL, player text NOT NULL, round_id text NOT NULL, total integer NOT NULL,
    PRIMARY KEY (version, level, player)
);
CREATE TABLE IF NOT EXISTS market.ai_leaderboard (
    version text NOT NULL REFERENCES market.ai_versions,
    player text NOT NULL, place integer, levels integer NOT NULL,
    profit bigint NOT NULL, average integer NOT NULL,
    wins integer NOT NULL, ties integer NOT NULL,
    too_long integer NOT NULL, refused integer NOT NULL,
    wrong_form integer NOT NULL, against_rules integer NOT NULL,
    PRIMARY KEY (version, player)
);
-- The prices that the live results were made with. Older databases don't have this column yet.
ALTER TABLE market.ai_live ADD COLUMN IF NOT EXISTS prices text REFERENCES market.versions;
-- The game asks this first. It is empty if the live prices or clues are not exactly the ones that
-- the AIs had.
CREATE OR REPLACE VIEW market.ai_shown AS
SELECT ai.version
FROM market.ai_live AS ai JOIN market.live AS now ON now.version = ai.prices
WHERE ai.version IS NOT NULL;
"""

PAIR = """
UPDATE market.ai_live
SET prices = %s, changes = changes + CASE WHEN version = %s THEN 1 ELSE 0 END
WHERE prices IS DISTINCT FROM %s
"""


def set_up_results(connection: psycopg.Connection) -> None:
    """The tables of the prices must be there already."""
    with connection.transaction():
        connection.execute(CREATE)


def read_market(
    connection: psycopg.Connection, version: str | None, levels: Collection[int]
) -> tuple[dict[int, GameRound], dict[int, Answer]]:
    """The prices and the perfect answers of these levels, from the game's own database."""
    chosen = [version, list(levels)]
    prices = connection.execute(
        "SELECT level, slot, day, cents FROM market.level_prices"
        " WHERE version = %s AND level = ANY(%s) AND day >= 1",
        chosen,
    )
    answers = connection.execute(
        'SELECT level, round_id, "limit", engine, total FROM market.perfect_answers'
        " WHERE version = %s AND level = ANY(%s)",
        chosen,
    )
    best = {row[0]: Answer(*row) for row in answers}
    return game_rounds(PriceRow(*row) for row in prices), best


def publish_results(
    connection: psycopg.Connection, tables: Tables, prices: Live, expected: Live
) -> Live:
    """Everything goes live together. `prices` are the live prices that the moves were played with.

    `expected` is the live version of the results when this job started.
    """
    levels = {row[0] for row in tables["ai_results"]}
    if not levels:
        raise GateError("no level is finished by all 4 AIs")

    def check(_: Live) -> None:
        # Nobody can change the prices until our change is finished.
        if live_on(connection, MARKET, "SHARE") != prices:
            raise GateError("the prices changed during this job")
        if _count_shown(connection) > len(levels):
            raise GateError("these results have fewer levels than the live ones")
        # Other prices with the same results are a change too.
        connection.execute(PAIR, [prices.version, name_of(AI, tables), prices.version])

    return save(connection, AI, tables, expected, check)


def _count_shown(connection: psycopg.Connection) -> int:
    row = connection.execute(
        "SELECT count(DISTINCT level) FROM market.ai_results JOIN market.ai_shown USING (version)"
    ).fetchone()
    return row[0] if row else 0
