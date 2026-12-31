# AI players

ChatGPT, Claude, Grok and DeepSeek play the same levels as a person, one day at a time. All moves are collected before anybody plays, so the game never calls an AI for a player.

**The same for everybody.** Every AI gets the same text: the rules, the prices, the 3 clues, its cash and its shares. The prices are daily for the 30 days before the level and up to today, one per week for the rest of the last year, and one per month before that, back to December 2016. It also gets the change over 1 week, 1 month, 3 months, 1 year, 5 years and the whole history. No tools, the same limit for the length of an answer.

**What the AI never gets:** stock names, dates and later prices. The history is cut at today before anything is calculated. A test changes every later number, and the text of today stays the same, on all 29 days.

**The players:** GPT-6.2 Sol, Claude Sonnet 5.6, Grok 4.7 and DeepSeek V4.1 Flash. All answers came through OpenRouter. The first three models ran at their makers. DeepSeek is an open model that many companies run, and we always use the same one, Fireworks.

**The AI never counts.** It only says "buy", "sell" or nothing. The engine checks every order and counts the money. If one order breaks a rule, the whole day is a wait, and we count it.

## Two runs

| Run | What the AIs saw | Answers | Text version |
|---|---|---|---|
| Short history, December 24, 2026 | Prices of 30 days, 4 clues | `ai/` | `b7800d58fd22`, code at commit `e2c3790` |
| Extended history | Also weekly and monthly prices back to December 2016, 3 clues | `ai_extended/` | `fda7b4221350` |

We changed the game after the first people had tried it. We already knew the results of the first run then. Both runs are kept, with the same models, levels, order of the stocks, start money, scoring and random player. The second run can't prove that more history helps an AI: ten levels are too few.

**Decided before the first question of the second run:** 4 AIs, levels 1 to 10, 29 days each, so 1,160 answers, and level 1 counts. It may cost at most $35. After level 1 it goes on only if the bill matches our own count and ten times the price of level 1 fits into the limit. We never look at the results to decide if it goes on. An answer is asked again only if it was broken and cost nothing. The results are published, good or bad.

**What came out:** 1,160 answers for $19.00. 83 of 1,160 could not be used: all from DeepSeek, too long and cut off. 7 more questions were refused because a service was busy. They cost nothing and were asked again.

**The public list:** `proof/bot_answers.csv` has one line for each of these answers, without any stock price or text. It is made from the saved replies with `python -m stock_players.proof KEY_FOLDER`, and a test checks the form of every line. The scores in the game come from these answers, and nowhere else.

## Real money

| Rule | How |
|---|---|
| Never pay twice by accident | Every question is on the disk **before** it is sent, and every reply before anybody uses it. After a stop, only missing days are asked |
| If we can't know, we stop | After a timeout, a crash or a strange reply, maybe we paid and maybe not. All AIs stop, the highest price stays counted, and a person looks at the bill and decides (`again`) |
| Never pass the limit | Before each question we set aside the most it can cost. The limit counts everything in the file. The key has its own limit at the service, too. A forgotten limit stops the command |
| A price that can't be right | If an answer costs more than possible, all AIs stop until a person has looked at the bill (`accept`) |
| Small steps | First only one question for each AI, and a person looks at these answers. Later all AIs play the same day at the same time, so after a problem nobody runs ahead |
| One program at a time | A second program with the same file is refused |
| No surprise in the data | The levels must have the same fingerprint that the gate on Databricks accepts. This is checked before the first question |
| No damaged answers | Each line has a fingerprint of all lines before it, and there is a second copy. If both files lose the same last lines, the program can't know. If the disk is full at the moment of saving, an answer can be lost, but it is never asked again without a person |

## Fair counting

| What happens | What counts |
|---|---|
| Orders against the rules | The day is a wait, counted as "against the rules" |
| Wrong form, too long, or refused | The day is a wait, and each one is counted separately |
| Refused, but reported as an error | Also counts as refused, once |
| An error of the service | Never counts against the AI. The game stops until it is clear |
| An answer from another model or company | Not used. The game stops |

ChatGPT, Claude and Grok use the thinking level "medium". It is the normal level of ChatGPT and Claude, but Grok normally uses "high". DeepSeek has no "medium", so it uses "high", its normal level. The same word doesn't mean the same amount of thinking for each AI.

**Two simple players** to compare with: one does nothing, and one makes random legal moves with a fixed seed (`stock-game-random-player-1`). It goes from stock A to E, so on one day it can't buy A with money from selling E.

**An honest limit:** names and dates are left out, but an AI may know old prices by heart and recognize a stock or a time. A longer history makes that easier. This is a game and an experiment, not a scientific test. Nobody here predicts the market.

- Run every check: `./check.sh`. The AI in the tests is made up, and no test can reach the internet.
- Look through the texts of all real levels: `python -m stock_players check KEY`. On December 25, 2026: 5,800 texts, no name and no date.
- Take out the moves for Databricks, without prices or texts: `python -m stock_players.export KEY RELEASES_FOLDER`. It asks no AI anything.
- All commands: `python -m stock_players`. **`first` and `play` cost real money.**

The saved answers contain prices, so they are not in this repository.
