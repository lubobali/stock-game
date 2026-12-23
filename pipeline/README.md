# Pipeline

Turns the price files into checked levels for the game, with Spark on Databricks.

| Step | What happens |
|---|---|
| Bronze | Every line of the price files, unchanged, as text |
| Silver | Whole cents and real dates. Nothing is repaired: wrong text becomes empty, and a check finds it |
| Gold | For each level: 5 stocks, 281 days of prices, and 4 clues for each of the 30 played days |
| Checks | 9 checks. They report only names and counts, never a price |

**Two programs must agree.** `../prices` calculates the same tables with plain Python and exact fractions. On December 23, 2026, all 251,200 clean prices, 140,500 level prices and 15,000 clue rows were equal.

**The clues never know the future.** A test changes every later price and volume, and the clues of today stay the same.

- Run every check: `./check.sh`. It needs Java 17. The prices in the tests are made up.
- Compare with the real files on this computer: `uvx uv@0.13.15 run python tools/compare.py RELEASE_FOLDER KEY_FOLDER`

Not on Databricks yet: that is the next step.
