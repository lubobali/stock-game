# AI players

ChatGPT, Claude and Grok play the same levels as a person, one day at a time. All moves are collected before anybody plays, so the game never calls an AI for a player.

**The same for everybody.** Every AI gets the same text: the rules, the prices of 30 days before the level and up to today, the 4 clues, its cash and its shares. No tools, the same effort setting, the same limit for the length of an answer.

**What the AI never gets:** stock names, dates and later prices. A test changes every later number, and the text of today stays the same.

**The AI never counts.** It only says "buy", "sell" or nothing. The engine checks every order and counts the money. If one order breaks a rule, the whole day is a wait, and we count it.

| Rule for real money | How |
|---|---|
| Never pay twice | Every answer is on the disk before anybody uses it. After a stop, only missing days are asked |
| Never pass the limit | Before each question we set aside the most it can cost. A question without an answer counts as paid |
| Never pay more than planned | Every question has a highest price for the model |
| Only a failure of the service is asked again | A bad answer is the player's own mistake |

**Two simple players** to compare with: one does nothing, and one makes random legal moves with a fixed seed (`stock-game-random-player-1`).

**An honest limit:** an AI may know old prices by heart and recognize a stock. This is a game and an experiment, not a scientific test. Nobody here predicts the market.

- Run every check: `./check.sh`. The AI in the tests is made up and costs nothing.
- Look through the texts of all real levels: `python -m stock_players check KEY_FOLDER`. On December 23, 2026: 5,800 texts, no name and no date.
- Let the AIs play. **This costs real money:** `python -m stock_players play KEY_FOLDER FILE FIRST LAST LIMIT`
- Show saved results: `python -m stock_players report KEY_FOLDER FILE FIRST LAST`

The saved answers contain prices, so they are not in this repository.
