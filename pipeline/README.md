# Pipeline

Turns the price files into checked levels for the game, with Spark on Databricks.

| Step | What happens |
|---|---|
| Bronze | Every line of the price files, unchanged, as text |
| Silver | Whole cents and real dates. Nothing is repaired: wrong text becomes empty, and a check finds it |
| **Gate 1** | 6 checks of the stock data. One bad row stops the run, and gold is not built |
| Gold | For each level: 5 stocks, 281 days of prices, and 4 clues for each of the 30 played days |
| **Gate 2** | 3 checks of the levels. One bad row stops the run before the game gets anything |
| Perfect answers | The game's own engine finds the most money anyone could have made in each level. Saved answers are used again only for the same prices, limit and engine, and are always played again. If their orders don't fit, the level is calculated again |
| Publish | Everything goes to the game's database in one step, or not at all. It accepts only the approved rows: `approved.json` has the fingerprint of the answer key. If a check failed or is missing, the game keeps the old version |

**Two programs must agree.** `../prices` calculates the same tables with plain Python and exact fractions. On December 23, 2026, all 251,200 clean prices, 140,500 level prices and 15,000 clue rows were equal.

**New prices need a new approval.** Make the release and the answer key in `../prices`, then run `tools/approve.py KEY_FOLDER RELEASE_FOLDER approved.json` and commit the file. It compares the complete history with the price files of the release and with a calendar of the stock exchange. A fingerprint shows no prices.

**The clues never know the future.** A test changes every later price and volume, and the clues of today stay the same.

- Run every check: `./check.sh`. It needs Java 17. The prices in the tests are made up.
- Compare with the real files on this computer: `uvx uv@0.13.15 run python tools/compare.py RELEASE_FOLDER KEY_FOLDER`
- Try the perfect answers and the gate with the real levels, in a temporary database on this computer (about 2 minutes): `PYTHONPATH=../app/tools uvx uv@0.13.15 run python tools/rehearse.py KEY_FOLDER approved.json`. On December 23, 2026, 100 of 100 totals and all 5,919 orders were equal.

**Errors are quiet.** An unexpected error shows only its kind and the line of code, because its text could have a price in it. This is true for every step that is our own code. Databricks writes the errors of the build itself, and only the owner can see them.

## The job

`start` checks that the uploaded files and the engine are exactly the approved ones. `clean` and `build` are two steps of one pipeline: `clean` makes bronze and silver and ends with gate 1, `build` makes gold and ends with gate 2. The gates are Databricks expectations (`expect_or_fail`), and a step starts only if the one before it passed. The checks report only names and counts, never a price. `solve` finds the perfect answers. `send` publishes: all or nothing. Only one run at a time is possible, and every step has a time limit.

- Upload the approved files. It never overwrites, and reads every file back:
  `uvx uv@0.13.15 run python tools/upload_release.py PROFILE ../data/releases APPROVED_NAME VOLUME_FOLDER`
- `databricks.yml` builds all 100 levels. The weekly schedule is paused until the first runs are checked by hand.

- **The game may only read the prices.** `start` gives its login the right to read, and no other right.
- **Try the job on Databricks with made-up prices:** `PYTHONPATH=tests uvx uv@0.13.15 run python tools/trial.py NEW_FOLDER RELEASES_FOLDER APP_LOGIN` makes a complete copy of the job with its own tables and files. It sends to a copy of the game's database, so the real game is never touched. Make that copy first; it deletes itself after a day: `databricks postgres create-branch projects/stock-game trial --ttl 1d`. With `bad-prices` or `bad-levels` at the end, the files have a planted mistake for every check of gate 1 or gate 2.

**A change from the plan:** every run reads the complete release again, without Auto Loader. Auto Loader adds only new files, so a second release would mix with the first one.

**Tried on Databricks on December 23, 2026, with 3 made-up levels:** the game's test copy got exactly the approved rows, in 10 minutes. Files with planted mistakes were stopped by 5 of the 9 checks, one changed file was stopped before the build, and the test copy kept the good version both times.

**Two gates, tried on Databricks on December 28, 2026, with the same made-up levels.** Before, all checks ran after gold. Now every check had its own planted mistake:

| Files | Result |
|---|---|
| Good | All 5 steps passed, and the test copy got exactly the approved rows |
| A mistake for every check of gate 1 | 6 of 6 checks found it. `build` never started, and gold and the test copy stayed the same |
| A level with a stock that doesn't exist | Gate 1 passed, 3 of 3 checks of gate 2 found it. `solve` never started, and the test copy stayed the same |

Databricks tried the bad prices 6 times, which took 16 minutes. Now it tries only once more.

**The first 3 real levels, the same evening:** all 9 checks found 0 bad rows, and the rows in the game's database have the approved fingerprint. A second run changed nothing. One run takes about 10 minutes, and about 5 of them are waiting for Databricks to start.

**All 100 levels, December 23, 2026:** 0 bad rows, and all 162,019 rows in the game's database have the approved fingerprint, so 100 of 100 perfect totals are right. The game changed once, from 3 to 100 levels. A second run changed nothing.

| Step | First run | Second run |
|---|---|---|
| start | 3.5 minutes | 3.6 minutes |
| build | 3.2 minutes | 3.0 minutes |
| solve | 17.5 minutes, 15 of them calculating | 3.1 minutes, everything was known |
| send | 0.5 minutes | 0.5 minutes |
| **All** | **25 minutes** | **10 minutes** |

## The results of the AIs

The saved answers stay on the computer that asked the AIs, because they have prices in them. `../players` takes out only the moves. One job on Databricks, `stock-game-ai`, does the rest:

| Part | What happens |
|---|---|
| Play again | Our engine plays every move with the prices that the game shows now. A missing, double or changed day stops everything. So does another total, or one that is better than the perfect answer |
| Results | Money after every day, average return, wins, ties, and unusable answers by kind. A win is the most money of the 4 AIs in a level. If more than one has it, it is a tie. "Do nothing" and "Random" are only there to compare, so they have no place |
| Open levels | A level is open when all 4 AIs and the 2 simple players have finished it, and every level before it is open. Only open levels are in the results |
| Gate | The same gate as for the prices. All tables go live together, or nothing changes |

**Old results never fit new prices by accident.** The game asks `market.ai_shown` for the version. It is empty as soon as one level has other prices than the AIs had.

New answers:
1. In `../players`: `python -m stock_players.export ../data/key ../data/ai_releases`. It prints the name of the new folder.
2. Rehearse everything on this computer, and approve it: `PYTHONPATH=../app/tools uvx uv@0.13.15 run python tools/approve_ai.py ../data/key ../data/ai_releases/NAME . ../ENGINE_FINGERPRINT`
3. Upload the folder with `tools/upload_release.py`, commit `approved_ai.json`, and start the job by hand. Only an approved release is sent, and Databricks must get exactly the approved results.

**A limit:** the total of each day shows how prices moved, so the game must never send the days that a player hasn't reached yet.
