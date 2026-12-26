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
