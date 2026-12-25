# Stock app

The web page of the stock game. The player gets five stocks, 30 days and $10,000 of game money, against four AIs. The result after a level comes next.

- Try it on this computer: `uvx uv@0.13.15 run python tools/run_local.py`, then open http://127.0.0.1:8123. The prices are made up. With a folder from `../pipeline/tools/load_local.py` it uses the approved real prices; that folder never goes to git. It needs Postgres (`brew install postgresql@17`).
- Run every check: `./check.sh`. The screen tests click through the game in Chrome, in phone and computer size. The tests use a real, empty Postgres and never touch Databricks.
- Put it on Databricks, from the folder above: `databricks bundle deploy && databricks bundle run stock_game`. This also makes the database.

- The game engine comes as one file in `packages/`, made from the approved copy in `../engine`: `PYTHONPATH=../engine/tools uv run python tools/pack_engine.py`. A test compares every file. `tools/try_alone.sh` installs only this folder in an empty place, like Databricks does.

How it works:

- The server decides which day it is. Every finished day is one row in Postgres (Lakebase on Databricks).
- The key of the table is player, game, level and day. So the same day can never count twice, also with two tabs open.
- The player is the ID from the Databricks login. We don't save an email or a name.
- The date moves with every day. The question for the prices of a stock stops at today's date, so the server never even reads a later price. A test changes the whole future on each of the 29 days, and no answer changes.
- The numbers on the buttons (1W to MAX) are calculated on the server. A test compares them with the numbers that the AI bots get. On December 25, 2026, all 2,350 real cases were equal.
- The chart is drawn by [TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts), Apache License 2.0. Our unchanged copy, its license and its notice are in `src/stock_app/static/lib`.
- The database logs in with a password that is valid for one hour, and it sleeps when nobody plays.

Two jobs keep the game online and the progress safe:

- `stock-game-nightly`, at 1:00 and 5:00 at night (Chicago time): copies the progress of all players to the volume `workspace.stock_game_backup.progress`, then turns the app off and on, because Free Edition stops an app after 24 hours. The game is away for a few minutes. If the copy fails, the restart still happens.
- `stock-game-keep-on`, every 5 minutes: turns the app on again if it is off for any reason, never off. Starting takes about 3 to 5 minutes. It pauses from 1 to 2 AM and from 5 to 6 AM, because the nightly job restarts the app then. Once an hour, and after every repair, it also checks that the database gives back the saved days. If it can't repair the app, it sends an email at once, and then about one an hour. It can't log in to the page like a player, so it doesn't test the page itself. When Databricks blocks the whole account for the day, this job can't help.

If a job fails, Databricks sends an email.

**Nobody needs the game right now?** Both jobs are paused by `keep_the_game_on` in `databricks.yml`, and the app is off, so it uses no units. To play again: set it to `UNPAUSED`, run `databricks bundle deploy`, and the next look turns the app on. The saved days and the levels stay in the database.

Bring a copy back:

1. Download the `.csv` and the `.sha256` file with the same name.
2. `uvx uv@0.13.15 run python jobs/copy_progress.py check copy.csv`. It refuses a copy that is cut off, changed or has a missing day.
3. Into an empty table, in `psql`: `\copy game.finished_days (player, game, level, day, finished_at) FROM 'copy.csv' (FORMAT csv, HEADER)`. A test does the same with every change.

Two checks by hand against the real Databricks:

- `tools/speed_test.py`: 10 made-up players save 290 days, in a database of their own that is removed afterwards.
- `tools/rights_test.py`: a normal player tries to open the database and read the copies, the price files, the price tables and the jobs. What would disturb the live game is not tried, only looked up in the rights.

Invite a player:

1. In Databricks: Settings, Identity and access, Users, add the email. Give no other rights: everybody in the workspace may open the app.
2. Send the player the address of the app. They log in with the same email.
3. The first time, Databricks shows "Permission Requested". The player clicks "Authorize".
