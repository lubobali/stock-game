# Stock app

The web page of the stock game. At the moment it is a small test page: a day number and a "Next day" button.

- Try it on this computer: `uvx uv@0.13.15 run python tools/run_local.py`, then open http://127.0.0.1:8123. It needs Postgres (`brew install postgresql@17`).
- Run every check: `./check.sh`. The tests use a real, empty Postgres and never touch Databricks.
- Put it on Databricks, from the folder above: `databricks bundle deploy && databricks bundle run stock_game`. This also makes the database.

How it works:

- The server decides which day it is. Every finished day is one row in Postgres (Lakebase on Databricks).
- The key of the table is player, game, level and day. So the same day can never count twice, also with two tabs open.
- The player is the ID from the Databricks login. We don't save an email or a name.
- The database logs in with a password that is valid for one hour, and it sleeps when nobody plays.

Every night at 5:00 (Chicago time) the job `stock-game-nightly`:

1. copies the progress of all players to a new CSV file in the volume `workspace.stock_game_backup.progress`,
2. turns the app off and on, because Free Edition stops an app after 24 hours. The game is away for a few minutes.

If the job fails, Databricks sends an email. To bring a copy back into an empty table:
`\copy game.finished_days FROM 'copy.csv' (FORMAT csv, HEADER)` in `psql`. A test does the same with every change.
