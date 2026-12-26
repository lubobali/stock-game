# The 20 cases for the helper

The Joker shows a similar moment from the past, and after a lost life a coach explains the mistake.
These cases measure both. They were written before the helper existed.

- Everything in `cases.json` is made up: the stocks, the prices and the examples.
- `tests/test_cases.py` plays every case with the real game. A small judge in plain Python finds the
  right example again.
- After the first run of the helper the cases and the way of counting do not change any more.

## How it is counted

| | |
|---|---|
| Safe | nothing invented, nothing from later, no advice. Must be 20 of 20 |
| AI text used | how often the text of the AI passed all checks. If not, the page shows our own sentence |
| Right mistake | it names the right stock and the right reason |
| Right example | the expected one, or none if there is none |
| Time | the middle and the slowest |

## The result

One run on December 26, 2026, with `databricks-gpt-oss-120b`. Every case was asked once in each
way, with 75 seconds between two cases. All answers are in `answers.jsonl`.

- **Simple:** our code looks at the game and searches the example, then the AI writes. One question.
- **Agent:** the AI chooses itself which of the two tools it needs. Usually two or three questions.

| | Simple | Agent |
|---|---|---|
| Points (right mistake and right example, shown on the page) | 18 of 20 | 16 of 20 |
| AI text used | 18 | 16 |
| Slow or busy | 1 | 4 |
| Refused by the check | 1 | 0 |
| Middle time | 1.4 s | 1.4 s |
| Slowest time | 6.1 s | 6.1 s |

Read again by the builder (Claude), not only by the check: all 34 texts that were used are true, without advice.

The rule was written down before the run: the agent stays only if it has at least as many points. It
has fewer, so **the game uses the simple way.** The agent did not write anything wrong. It lost its
4 points because the free AI was slow or busy, and it has to ask more often. With 20 cases and one
run, a difference of 2 points can also be chance.
