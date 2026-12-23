# Pipeline

Turns the price files into checked levels for the game, with Spark on Databricks.

| Step | What happens |
|---|---|
| Bronze | Every line of the price files, unchanged, as text |
| Silver | Whole cents and real dates. Nothing is repaired: wrong text becomes empty, and a check finds it |
| Gold | For each level: 5 stocks, 281 days of prices, and 4 clues for each of the 30 played days |
| Checks | 9 checks. They report only names and counts, never a price |
| Perfect answers | The game's own engine finds the most money anyone could have made in each level. Saved answers are used again only for the same prices, limit and engine, and are always played again |
| Gate | Everything goes to the game's database in one step, or not at all. If a check failed or is missing, the game keeps the old version |

**Two programs must agree.** `../prices` calculates the same tables with plain Python and exact fractions. On December 23, 2026, all 251,200 clean prices, 140,500 level prices and 15,000 clue rows were equal.

**The clues never know the future.** A test changes every later price and volume, and the clues of today stay the same.

- Run every check: `./check.sh`. It needs Java 17. The prices in the tests are made up.
- Compare with the real files on this computer: `uvx uv@0.13.15 run python tools/compare.py RELEASE_FOLDER KEY_FOLDER`
- Try the perfect answers and the gate with the real levels, in a temporary database on this computer (about 2 minutes): `PYTHONPATH=../app/tools uvx uv@0.13.15 run python tools/rehearse.py KEY_FOLDER`. On December 23, 2026, 100 of 100 totals and all 5,919 orders were equal.

Not on Databricks yet: that is the next step.
