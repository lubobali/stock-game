# stock-game

Can you out-trade ChatGPT, Claude, Grok and DeepSeek? You get $10,000, 5 real stocks and 30 trading days. Nobody knows tomorrow's prices.

**Status:** the game runs on Databricks. The data pipeline, the AI players, the engine and the web page are done, and the last small things are being finished.

## The bots really played

No score of a bot is made up. Before their scores went into the game, all four AIs played 10 levels, one day at a time: 4 bots x 10 levels x 29 days = **1,160 real answers**, on December 25, 2026, from 07:14 to 18:05 UTC.

| Bot | Model | Answers | Not usable | Cost |
|---|---|---|---|---|
| ChatGPT | GPT-6.2 Sol | 290 | 0 | $4.03 |
| Claude | Claude Sonnet 5.6 | 290 | 0 | $4.11 |
| Grok | Grok 4.7 | 290 | 0 | $9.97 |
| DeepSeek | DeepSeek V4.1 Flash | 290 | 83 | $0.89 |
| **All** | | **1,160** | **83** | **$19.00** |

- **How it worked:** every bot got the same rules, prices and clues up to today, but no stock names, no dates and no later price. It answered "buy", "sell" or nothing. The engine did all the math.
- **What went wrong:** 83 of 1,160 answers could not be used, all from DeepSeek. They were longer than the limit and were cut off. Such a day counts as a wait, and the result page says so.
- **The list:** [`players/proof/bot_answers.csv`](players/proof/bot_answers.csv) has one line for each answer: bot, level, day, model, time, seconds, cost, answer ID, and a fingerprint of the complete reply. It has no stock prices, because we may not publish them.
- **An honest limit:** only the owner of the account can look up an answer ID, so a visitor can't check the list alone. The fingerprints show if a saved reply was changed after the list was published.

More about the bots: [`players/README.md`](players/README.md).

## The engine

`engine/` holds the game rules and the money math, in plain Python with no extra packages.

- Money is always whole cents, and averages are exact fractions. Nothing is rounded until it is shown.
- One broken order cancels the whole move for that day, and the engine says why.
- The perfect answer is checked by a second, slow program that tries every possible way to play thousands of tiny rounds.
- Impossible data, like a missing or negative price, stops the round instead of changing a score.

Run every check, on Python 3.11 and 3.12 (needs [uv](https://docs.astral.sh/uv/)):

```
./engine/check.sh
```

`ENGINE_FINGERPRINT` is a hash of the approved engine. CI fails if any engine file is changed, added, renamed or removed without a new approved copy.

Past prices only. Not financial advice.
