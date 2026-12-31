<img src="app/src/stock_app/static/logo.webp" height="96" alt="Lubo Bali logo">

# Beat the Bots

**Can you out-trade ChatGPT, Claude, Grok and DeepSeek?** You get $10,000 of game money, 5 real stocks and 30 days. The prices are real and from the past, and you see them one day at a time.

**[Watch the video](https://youtu.be/pKt1MigKLWg)** (6 minutes) · **[Open the game](https://stock-game-7474646748657396.aws.databricksapps.com)** (needs a Databricks login that I give)

[![The first screen of the game](docs/pictures/home.jpg)](https://youtu.be/pKt1MigKLWg)

It looks like a game, but most of the work is under it: a data pipeline, four AI players, vector search and an AI coach that my code checks. Everything runs on Databricks Free Edition.

| | |
|---|---|
| **251,200** | rows of real stock prices, 100 stocks, 10 years |
| **9 of 9** | data checks caught the bad data that I planted in a test copy |
| **1,160** | real answers from the four AI bots, for $19 |
| **31,779** | moments from the past that the Joker can search |
| **2,894** | automatic tests |

## The best moments

| 1. Look and trade | 2. The Joker asks | 3. A similar moment |
|:---:|:---:|:---:|
| <img src="docs/pictures/buy.jpg" width="195" alt="Buying a stock below its price chart"> | <img src="docs/pictures/joker_asks.jpg" width="195" alt="The Joker asks which stock is in an uptrend"> | <img src="docs/pictures/similar_moment.jpg" width="195" alt="After a right answer: a similar moment from the past"> |
| Read the chart, then buy, sell or wait. | Three times in a level. A wrong answer costs a life. | Right? He shows what happened after a similar moment. |
| **4. The danger line** | **5. "Why did I lose?"** | **6. You beat the bots** |
| <img src="docs/pictures/danger.jpg" width="195" alt="A red warning close to the danger line"> | <img src="docs/pictures/why_did_i_lose.jpg" width="195" alt="The AI coach explains a lost level"> | <img src="docs/pictures/level_passed.jpg" width="195" alt="Level 2 passed, in first place, ahead of all 4 bots"> |
| Below $9,500 you lose a life. | An AI explains it, and my code checks the text. | 5 levels to win, and each one is harder. |

These are real screens, with real prices from the past and real scores of the bots.

## Behind the game

![The full diagram: pipeline, AI bots, live game, vector search, coach, governance and tests](docs/pictures/behind_the_game.jpg)

**Don't just believe me:** [the proof](docs/PROOF.md) has the green and the failed runs, the result of each of the 9 checks, who can read the gold tables, and what the AI check missed.

## How it works

**1. The pipeline.** Prices go through bronze, silver and gold tables. Gate 1 checks the stock data and gate 2 checks the levels. If a check fails, the game keeps its old, good data. The job runs every Sunday. [More](pipeline/README.md)

**2. The bots.** Each AI played before you, one day at a time. It never saw a stock name, a date or a later price. [More](players/README.md)

**3. The game.** A FastAPI app with a Postgres database (Lakebase). It can read the prices but not change them, and it never sends you a price from a later day. [More](app/README.md)

**4. The Joker.** Python makes the question and knows the answer. Then 7 numbers of the stock become a vector, and pgvector finds the most similar moment from the past.

**5. The AI coach.** Python does the math and the AI only writes. My code checks numbers, names and claims, and refuses advice. If a text doesn't pass, you get a sentence that I wrote. [The tests, with the bad results too](app/evals/README.md)

**6. The money engine.** Plain Python and whole cents. A second, slow program checks the best possible score: it tries every way to play thousands of tiny rounds.

## The bots really played

4 bots x 10 levels x 29 days = **1,160 real answers**, on December 25, 2026, from 07:14 to 18:05 UTC.

| Bot | Model | Answers | Not usable | Cost |
|---|---|---|---|---|
| ChatGPT | GPT-6.2 Sol | 290 | 0 | $4.03 |
| Claude | Claude Sonnet 5.6 | 290 | 0 | $4.11 |
| Grok | Grok 4.7 | 290 | 0 | $9.97 |
| DeepSeek | DeepSeek V4.1 Flash | 290 | 83 | $0.89 |
| **All** | | **1,160** | **83** | **$19.00** |

- **Not usable:** 83 of 1,160 answers, all from DeepSeek. They were longer than the limit and were cut off. Such a day counts as a wait, and the result page says so.
- **The list:** [`bot_answers.csv`](players/proof/bot_answers.csv) has one line for each answer: model, time, cost, answer ID and a fingerprint of the reply. It has no stock prices.
- **An honest limit:** only the owner of the account can look up an answer ID, so a visitor can't check the list alone.

## Try it on your computer

You need [uv](https://docs.astral.sh/uv/) and Postgres 17 with pgvector. This copy has made-up prices and made-up bot scores, and the page says so. It needs no account and no AI.

```
cd app
uvx uv@0.13.15 run python tools/run_local.py
```

Then open http://127.0.0.1:8123.

## Run every test

You also need Python 3.11 and 3.12, Chrome, and Java 17 for the pipeline. No test needs an account or costs money.

```
./engine/check.sh && ./prices/check.sh && ./players/check.sh && ./pipeline/check.sh && ./app/check.sh
```

## What is where

| Folder | What is in it |
|---|---|
| [`prices/`](prices/README.md) | The 100 stocks, and how the price files are made and checked |
| [`pipeline/`](pipeline/README.md) | Bronze, silver, gold and the two gates |
| [`players/`](players/README.md) | How the four AI bots were asked, and all their answers |
| `engine/` | The money math. `ENGINE_FINGERPRINT` is its hash, so no change goes unseen |
| [`app/`](app/README.md) | The web page, the Joker and the AI coach |
| `databricks.yml` | The pipeline, the jobs, the database and the app as code |

## Known limits

- **You and the bots don't play exactly the same game.** You see the names of the stocks and the dates, and the bots did not. The bots have no Joker and no danger line.
- **One level is mostly luck.** The bots played 10 levels each. That is not enough to say which AI is the best trader.
- **The checks of the AI texts are strict, but they are no proof.** A text needs facts that my code can check, and it may not give advice. If a text does not pass, the player gets a sentence that I wrote. In my published tests there are untrue answers too, see `app/evals/`.
- **"Similar" means a similar price movement.** The Joker compares 7 numbers of a stock. He does not know why a price moved, and next time it can go differently.
- **The industries of the companies are from December 2026**, also for older levels.
- **No price files are in this repository**, because I may not publish them. So the real levels can't be rebuilt from here, only the made-up ones.
- **Free Edition stops an app after 24 hours.** A job can start it again, but the game can be away for some minutes.

## Credits

- Charts: [TradingView Lightweight Charts™](https://github.com/tradingview/lightweight-charts) 5.4.0, Copyright (c) 2026 [TradingView, Inc.](https://www.tradingview.com/), Apache License 2.0. The license and the notice are in `app/src/stock_app/static/lib`.
- Industries: the GICS names from the lists of the S&P 500, 400 and 600 companies on Wikipedia, read on December 27, 2026.
- The names and logos of the AI bots, of Databricks and of the companies belong to their owners. They only show who is meant. None of them supports or checked this project.

Past prices only. Game money only. Not financial advice.
