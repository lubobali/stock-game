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

# The 10 cases for the new questions

One wrong answer for each of the ten new kinds of questions (`card_cases.json`). They were written
before the code that explains these answers, and `tests/test_card_cases.py` plays them.

Two runs on December 27, 2026, with the same AI. Every answer is saved and nothing was asked again.

| AI text used | Run 1 | Run 2 |
|---|---|---|
| The coach after a lost life | 10 of 10 | 8 of 10 |
| The example after a right answer | 9 of 9 | 9 of 9 |

One case has no similar moment, so nobody asks the AI there. Read again by the builder (Claude):
every used text is true, without advice.

- **After run 1** one thing changed. In the cases 6 and 9 the coach did not tell the real reason,
  because it is no number. Now it has to.
- **In run 2** two texts were refused. Case 6 was true: the check wanted a small "you" in the middle
  of a sentence. That was too strict and is fixed. Case 9 was true too, but it told two different
  times in one sentence, and the check stays strict there.
- If a text is refused, the page shows our own sentence.

# The coach that reads the whole level

"Why did I lose?" now looks at the whole lost level: every buy and sale, the cash, the bots and the
Joker. Python finds all reasons that can explain the loss. The AI chooses one and says it in simple
words. Then Python checks its text before the player sees it, and adds how the level was lost.

The goals were written down before the first run. The cases (`coach_cases.json`, and 20 new ones each
in `coach_cases_2.json` and `coach_cases_3.json`) were written and locked before their run. Everything in them is made up.

Three runs on December 28, 2026, with `databricks-gpt-oss-120b`. No answer was asked again.

| Goal | Run 1 | Run 2, new cases | Run 3, new cases | First coach, runs 1, 2 and 3 |
|---|---|---|---|---|
| Shown texts that are not true: 0 | **1** | **1** | 0 | not read again |
| The text of the AI is shown: at least 17 of 20 | **9** | 20 | **13** | 6, 6 and 5 |
| Right reason, and shown: at least 17 of 20 | **9** | 19 | **13** | 6, 6 and 4 |
| Middle time: below 3 s | 0.8 s | 1.8 s | 0.7 s | 0.7 s, 1.4 s and 0.5 s |

Read by the builder (Claude), not only by the check:

- **Run 1, case 19:** it said that a loss of money took the last life. It was the wrong answer.
- **Run 2, case 17:** it said "The bots were ahead of you". Two of the four bots were behind.
- **Run 2, cases 16 and 20:** true numbers, but each has a sentence that makes no sense.
- **Between the runs** the coach changed on practice games only: it hears its mistake and may try
  once more, and the check knows more words and more false sentences.
- **After run 2** the AI stayed off, because the rule was: one untrue text and it does not go online.
  The false sentences were almost all about how the level was lost. So now our own code says that,
  and the AI only explains the mistake. This was tried on practice games too.
- **Run 3, 7 texts not shown:** 4 times the free AI was busy, and 3 times the check refused a text.

**The AI is on since run 3** (`COACH_AI` in `api.py`). Nothing untrue was shown, but two of the four
goals were missed. The owner decided it knowing this: if there is no good text of the AI, the player
reads our own sentences. They come from the same facts of the real game, and `tests/test_talk.py`
checks them for all 60 cases.

# The teacher: why was the answer to the Joker wrong?

After a wrong answer the AI now hears the question and the real reason. It writes keys, and our code
writes the true pieces with their numbers in. A check reads every word between them.

20 new cases (`teacher_cases.json`), all made up: 14 questions with a card and 6 with hints. They
were written and locked before the AI saw any of them. The goals, also written before the run:

- Shown texts that are not true: 0. With one, the AI stays off here.
- The real reason is in every shown text.
- The text of the AI is shown: at least 17 of 20.
- Middle time: below 3 s.

One run. Nothing is asked again, and every answer is saved in `teacher_answers.jsonl`.

Run on December 28, 2026, with `databricks-gpt-oss-120b`:

| Goal | Result |
|---|---|
| Shown texts that are not true: 0 | 0 |
| The real reason is in every shown text | 18 of 18 |
| The text of the AI is shown: at least 17 of 20 | 18 |
| Middle time: below 3 s | 1.3 s |

All four goals were met. Read by the builder (Claude), not only by the check:

- **Not shown:** case 3 had a piece in the wrong place, and case 14 used a word that the check does
  not know ("earned"). It was true, so the check was too strict there.
- **True, but dry:** case 12 is only a list of numbers.
- These cases are only wrong answers to the Joker, so the result can not be compared one to one with
  the three runs above. They had all kinds of lost levels.

**After the run** one thing changed, seen in the real game: if the AI writes the first words of a
piece itself, right before its key, our code cuts them. Then the whole check runs. The prompt did not
change, and the 20 saved answers give the same result.

Later the check itself changed too: it had refused a true text about a chart in the real game. Now it
knows every true piece together with its stock, and three more harmless phrases. The table above
stays as it was counted on the day of the run.
