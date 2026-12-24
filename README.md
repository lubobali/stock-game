# stock-game

Can you out-trade ChatGPT, Claude, Grok and DeepSeek? You get $10,000, 5 real stocks and 30 trading days. Nobody knows tomorrow's prices.

**Status:** in progress. The engine plays a round, counts the money and finds the perfect answer: the most anyone could have made. The data pipeline, the AI players and the game screen come next.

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
