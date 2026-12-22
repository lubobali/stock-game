# Seven planted bugs

We put each bug into a copy of the solver, one at a time, and ran the tests. **The tests caught all 7.** A crash or a syntax error doesn't count as caught. Without a bug, every test passes.

| Bug | What it does | Caught | Tests that saw a wrong answer | Crashes | Example |
|---|---|---|---:|---:|---|
| Last day | Ignores the price change from the day before the last to the last day | yes | 30 | 0 | `test_examples_worked_out_by_hand[spends every cent]` |
| One share | Buys at most one share of each stock per day | yes | 31 | 0 | `test_examples_worked_out_by_hand[spends every cent]` |
| One stock | Never mixes two stocks on the same day | yes | 15 | 0 | `test_examples_worked_out_by_hand[mixes two stocks]` |
| Last cent | Never spends exactly all the cash | yes | 29 | 0 | `test_examples_worked_out_by_hand[spends every cent]` |
| Lost change | Forgets the cash left after buying | yes | 22 | 0 | `test_examples_worked_out_by_hand[keeps the change]` |
| No reinvesting | Uses only the starting cash each day, not the new total | yes | 15 | 0 | `test_examples_worked_out_by_hand[uses the new money]` |
| Wrong limit | Says "too big" when the total is exactly at the limit | yes | 12 | 0 | `test_exactly_the_limit_is_an_answer_and_one_cent_more_is_too_big` |

Run it again: `python tools/planted_bugs.py`

These 7 bugs were chosen before the tests were finished, so they show that the tests cover these mistakes, not that no other bug is possible.
