# Seven planted bugs

We put each bug into a copy of the solver, one at a time, and ran the solver's tests. **The tests caught all 7.**

A bug counts as caught only if its tiny example gives the expected wrong answer and a test saw a wrong answer too. Crashes are counted separately. Tests about which of two equally good answers comes back don't count. Without a bug, every test passes. "Failed tests" shows how many tests noticed, not how many bugs there are. Amounts are in cents.

| Bug | What it does | Example: right | With the bug | Caught | Failed tests | Crashes |
|---|---|---:|---:|---|---:|---:|
| Last day | Ignores the price change from the day before the last to the last day | 2 | 1 | yes | 38 | 0 |
| One share | Keeps at most one share of each stock per day, and leaves the rest in cash | 9 | 5 | yes | 38 | 0 |
| One stock | Never mixes two stocks on the same day | 15 | 14 | yes | 16 | 0 |
| Last cent | Never spends exactly all the cash | 3 | 2 | yes | 33 | 0 |
| Lost change | Forgets the cash left after buying | 4 | 3 | yes | 27 | 0 |
| No reinvesting | Uses only the starting cash each day, not the new total | 4 | 2 | yes | 16 | 0 |
| Wrong limit | Says "too big" when the total is exactly at the limit | 2 | too big on day 2 | yes | 16 | 0 |

The examples are in `tools/planted_bugs.py`. Run it again:

```
cd engine
uv run --locked python tools/planted_bugs.py
```

We chose these 7 bugs before we wrote the solver. The result shows that the tests notice these mistakes, not that no other bug is possible.
