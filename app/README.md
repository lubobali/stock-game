# Stock app

The web page of the stock game. At the moment it is a small test page: a day number and a "Next day" button.

- Start it on this computer: `uvx uv@0.13.15 run python -m stock_app`, then open http://127.0.0.1:8123
- Run every check: `./check.sh`
- Put it on Databricks, from the folder above: `databricks bundle deploy && databricks bundle run stock_game`
- The server decides which day it is. The same click never counts twice, also with two tabs open.
- The day is only in memory for now, so a restart begins at day 1, and everybody shares the same day.
