# AI players

ChatGPT, Claude and Grok play the same levels as a person, one day at a time. All moves are collected before anybody plays, so the game never calls an AI for a player.

**The same for everybody.** Every AI gets the same text: the rules, the prices of 30 days before the level and up to today, the 4 clues, its cash and its shares. No tools, the same effort setting, the same limit for the length of an answer.

**What the AI never gets:** stock names, dates and later prices. A test changes every later number, and the text of today stays the same.

**The AI never counts.** It only says "buy", "sell" or nothing. The engine checks every order and counts the money. If one order breaks a rule, the whole day is a wait, and we count it.

## Real money

| Rule | How |
|---|---|
| Never pay twice by accident | Every question is on the disk **before** it is sent, and every reply before anybody uses it. After a stop, only missing days are asked |
| If we can't know, we stop | After a timeout, a crash or a strange reply, maybe we paid and maybe not. All AIs stop, the highest price stays counted, and a person looks at the bill and decides (`again`) |
| Never pass the limit | Before each question we set aside the most it can cost. The limit counts everything in the file. The key has its own limit at the service, too. A forgotten limit stops the command |
| A price that can't be right | If an answer costs more than possible, all AIs stop until a person has looked at the bill (`accept`) |
| Small steps | First only one question for each AI, and a person looks at the 3 answers. Later all AIs play the same day at the same time, so after a problem nobody runs ahead |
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

All three AIs use the effort setting "medium". It is the normal setting of ChatGPT and Claude, but Grok normally uses "high". The same word doesn't mean the same amount of thinking for each AI.

**Two simple players** to compare with: one does nothing, and one makes random legal moves with a fixed seed (`stock-game-random-player-1`). It goes from stock A to E, so on one day it can't buy A with money from selling E.

**An honest limit:** an AI may know old prices by heart and recognize a stock. This is a game and an experiment, not a scientific test. Nobody here predicts the market.

- Run every check: `./check.sh`. The AI in the tests is made up, and no test can reach the internet.
- Look through the texts of all real levels: `python -m stock_players check KEY`. On December 23, 2026: 5,800 texts, no name and no date.
- All commands: `python -m stock_players`. **`first` and `play` cost real money.**

The saved answers contain prices, so they are not in this repository.
