"""The tables with the saved games. The app makes them when it starts, and never deletes a row."""

CREATE_TABLES = """
CREATE SCHEMA IF NOT EXISTS game;
CREATE TABLE IF NOT EXISTS game.players (
    player text PRIMARY KEY CHECK (player <> ''),
    joined_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS game.level_starts (
    player text NOT NULL REFERENCES game.players,
    game integer NOT NULL CHECK (game >= 1),
    level integer NOT NULL CHECK (level BETWEEN 1 AND 100),
    prices text NOT NULL,
    ai text NOT NULL,
    engine text NOT NULL,
    started_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (player, game, level)
);
CREATE TABLE IF NOT EXISTS game.days (
    player text NOT NULL,
    game integer NOT NULL,
    level integer NOT NULL,
    day integer NOT NULL CHECK (day BETWEEN 1 AND 29),
    -- [["A", "buy", 10], ...]. An empty list is a wait.
    orders jsonb NOT NULL CHECK (jsonb_typeof(orders) = 'array'),
    saved_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (player, game, level, day),
    FOREIGN KEY (player, game, level) REFERENCES game.level_starts
);
CREATE TABLE IF NOT EXISTS game.level_results (
    player text NOT NULL,
    game integer NOT NULL,
    level integer NOT NULL,
    total bigint NOT NULL,
    finished_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (player, game, level),
    FOREIGN KEY (player, game, level) REFERENCES game.level_starts
);
-- `level` says which prices, `step` is the number on the screen. In the first game they are equal.
-- It may be empty, so the version before this one could still start a level. This fills it.
ALTER TABLE game.level_starts ADD COLUMN IF NOT EXISTS step integer;
UPDATE game.level_starts SET step = level WHERE step IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS one_level_per_step ON game.level_starts (player, game, step);
-- `rules` is the version of the rules of the game, and `rows` the order of the stocks on the page.
-- Every level from before this change was played by rules 1, with the rows in the old order.
ALTER TABLE game.level_starts
    ADD COLUMN IF NOT EXISTS rules integer NOT NULL DEFAULT 1 CHECK (rules >= 1),
    ADD COLUMN IF NOT EXISTS rows text NOT NULL DEFAULT 'ABCDE'
        CHECK (rows ~ '^[A-E]{5}$' AND rows !~ '(.).*\\1');
-- `passed` and `why` are empty in a level that was played by rules 1. It is never judged again.
ALTER TABLE game.level_results
    ADD COLUMN IF NOT EXISTS passed boolean,
    ADD COLUMN IF NOT EXISTS why text CHECK (why IN ('question', 'danger', 'bots')),
    DROP CONSTRAINT IF EXISTS why_not,
    ADD CONSTRAINT why_not CHECK (
        CASE WHEN passed IS NULL THEN why IS NULL ELSE passed = (why IS NULL) END
    );
-- The questions of the Joker. `answer` is the right one, `given` the one of the player.
CREATE TABLE IF NOT EXISTS game.questions (
    player text NOT NULL,
    game integer NOT NULL,
    level integer NOT NULL,
    day integer NOT NULL,
    kind text NOT NULL,
    -- [["week", "fell"], ["calm", "lowest"]]
    clues jsonb NOT NULL CHECK (jsonb_typeof(clues) = 'array'),
    answer text NOT NULL CHECK (answer IN ('A', 'B', 'C', 'D', 'E')),
    given text CHECK (given IN ('A', 'B', 'C', 'D', 'E')),
    asked_at timestamptz NOT NULL DEFAULT now(),
    answered_at timestamptz,
    PRIMARY KEY (player, game, level, day),
    FOREIGN KEY (player, game, level) REFERENCES game.level_starts,
    CHECK ((given IS NULL) = (answered_at IS NULL))
);
-- Day 1 by rules 2, day 4 by rules 3.
ALTER TABLE game.questions
    DROP CONSTRAINT IF EXISTS questions_day_check,
    ADD CONSTRAINT questions_day_check CHECK (day IN (1, 4, 11, 21));
-- One of the ten new questions: the whole card, as the player saw it. It has no clues.
ALTER TABLE game.questions
    ADD COLUMN IF NOT EXISTS card jsonb,
    DROP CONSTRAINT IF EXISTS card_or_clues,
    ADD CONSTRAINT card_or_clues CHECK ((card IS NULL) = (jsonb_array_length(clues) > 0));
"""
