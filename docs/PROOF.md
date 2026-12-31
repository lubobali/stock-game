# The proof

What I say in the [README](../README.md), and how you can check it. All of this ran on Databricks Free Edition. Times are US Central, and my email is covered in the pictures.

## 1. Every run of the real job

![Six green runs of the job, and the Sunday timer](pictures/databricks_job.jpg)

I started these 6 runs by hand. The timer (every Sunday, 2:30 AM) is on since December 30, 2026, so its first own run is on January 3, 2027.

## 2. Bad data stops the job

I made a test copy of the job with made-up prices, and planted a mistake for every check.

**Bad prices: gate 1 failed the step `clean`.** `build`, `solve` and `send` never started, so gold was never built. Run 645230755728751, December 28.

![Gate 1 stopped the job after the step clean](pictures/gate_1_failed.jpg)

**Bad level: gate 2 failed the step `build`.** `solve` and `send` never started, so the game got nothing. Run 819567067071582, December 28.

![Gate 2 stopped the job after the step build](pictures/gate_2_failed.jpg)

## 3. The result of each check

| Gate | Check | Bad rows, planted mistakes | Bad rows, real data |
|---|---|---:|---:|
| 1 | Every line fits the columns | 1 | 0 |
| 1 | Every stock has every trading day once | 2 | 0 |
| 1 | The price is between 1 cent and $10,000 | 1 | 0 |
| 1 | The price is inside the range of the day | 1 | 0 |
| 1 | The volume is over 0 | 2 | 0 |
| 1 | Splits are already in the prices | 1 | 0 |
| 2 | Every level has 5 different stocks and the right dates | 1 | 0 |
| 2 | Every level has the right price on every day | 281 | 0 |
| 2 | The clues are complete | 30 | 0 |

- **Real data and gate 2:** read from the tables `stock_checks` and `level_checks` on December 30.
- **Gate 1 with planted mistakes:** I wrote these numbers down after the run on December 28. The next run replaced the table, so I can't show it any more.
- **The mistakes:** you can read them in [`trial.py`](../pipeline/tools/trial.py), and [`test_trial.py`](../pipeline/tests/test_trial.py) tests them without Databricks.

## 4. Who can read gold

![The bronze, silver, gold and gate tables in Unity Catalog](pictures/databricks_tables.jpg)

Effective grants in Unity Catalog, with the inherited ones, read on December 30, 2026:

| Where | Who | Rights |
|---|---|---|
| Catalog `workspace` | everybody in my workspace | `USE_CATALOG` only |
| Schema `stock_game_prices` | nobody except me, the owner | no grants |
| `levels`, `level_prices`, `level_clues` (gold) | nobody except me, the owner | no grants |
| `bronze`, `silver` | nobody except me, the owner | no grants |

`USE_CATALOG` alone opens no table. The catalog belongs to the workspace admins, who could give themselves more rights. I am the only admin.

The app has no grants on this schema or these tables either. It reads a copy in Lakebase (Postgres), schema `market`:

| Right of the app in `market` | |
|---|---|
| `USAGE` on the schema | yes |
| `CREATE` in the schema | no |
| `SELECT` on all 17 tables | yes |
| `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE` | no, on all 17 tables |

So the game can read a price, but it can't change one.

## 5. The same job again changes nothing

| Full run with 100 levels | Fingerprint (SHA-256 of all rows) | What was saved |
|---|---|---|
| Dec 23, 10:09 PM | `81980cb4a24c…` | 100 levels, 140,500 prices, 15,000 clues |
| Dec 23, 10:34 PM | `81980cb4a24c…` | nothing, it was the same |
| Dec 25, 3:32 PM | `81980cb4a24c…` | nothing, it was the same |
| Dec 28, 1:14 PM | `81980cb4a24c…` | nothing, it was the same |

The database counts every change of the live version. The count is 2: a small first try with 3 levels, and the run of 10:09 PM.

## 6. "Passed" is not the same as "true"

These are two different tasks, so don't add the numbers. Each test has 20 new cases with made-up stocks.

**"Why did I lose?"** It had 4 goals. The two most important: 0 untrue texts, and at least 17 of 20 texts shown.

| Test | AI text shown | Untrue, but passed my check | Goals |
|---|---:|---:|---|
| 1 | 9 of 20 | 1 | both missed |
| 2 | 20 of 20 | 1 | untrue text: missed |
| 3 | 13 of 20 | 0 | 17 of 20 shown: missed |

In test 3, 7 texts were not shown: 4 times the free AI was busy, and 3 times my check refused the text. Test 3 missed 2 of its 4 goals. I put this coach online knowing that, because no untrue text got through.

**"Why was my answer to the Joker wrong?"**

| Test | AI text shown | Untrue, but passed my check | Goals |
|---|---:|---:|---|
| 1 | 18 of 20 | 0 | all 4 reached |

- **No player saw the 2 untrue texts.** This coach went online after test 3. Today the check refuses both of them.
- **When there is no good AI text,** the player gets a sentence that I wrote, with the same facts.
- **20 cases are few.** 0 untrue in a test does not mean that it can never happen.

All goals, cases and answers: [`app/evals`](../app/evals/README.md)
