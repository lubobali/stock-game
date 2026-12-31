# Prices

Gets real past prices, checks them and picks the rounds. The price files stay on my computer and are never in this repo.

1. **Before the download:** the first 50 stocks, the dates and the random seed were saved in `src/stock_prices/plan.toml`. The code that picks the rounds was committed before the download too, and it never sees a price.
2. **Prices:** daily closing prices from Yahoo Finance, adjusted for stock splits but not for dividends, rounded once to whole cents.
3. **Checks:** it stops if there is a missing or double day, an impossible price or volume, a close outside the range of the day, a split that isn't in the old prices, a year with too few or too many trading days, or a day that isn't in a separate calendar of the New York Stock Exchange. It never fills in a price.
4. **Rounds:** 100 random rounds, each with 5 stocks and 30 days.

| The most anyone could have made, starting with $10,000 | 100 rounds |
|---|---:|
| Lowest | $13,602.92 |
| Middle | $17,012.97 |
| Highest | $44,364.26 |

No round passes the $100,000 limit.

5. **Answer key:** all clean prices, levels, clues and perfect answers, calculated here with exact fractions. The pipeline on Databricks does the same in its own way and must get exactly the same rows. The perfect answers use the same engine in both places, so for them this only shows that nothing changed on the way.
6. **Release:** the files for Databricks in one folder that never changes. Its name is the fingerprint of its content, and the approved name is in `release.txt`.

**One change, made once:** the first version, a pilot, had 50 stocks. After we saw its 100 results (highest $47,821.55), we added 50 more stocks for more variety and picked the rounds again with the same seed. Each group of stocks was committed before its own download. No AI had played yet, and nothing was public.

**Honest limits:** these companies are famous today, so most of them did well. Rounds can overlap: sometimes a stock comes back with a few of the same days. The bots never saw a date, but people see the dates in the game, so someone can look up what happened next. All prices come from one source, so a wrong price that looks normal could stay hidden.

```
./check.sh                                         every check, without Yahoo
uv run --locked python -m stock_prices download    only the files that are missing
uv run --locked python -m stock_prices check
uv run --locked python -m stock_prices totals
uv run --locked python -m stock_prices key         the complete answer key, about 2 minutes
uv run --locked python -m stock_prices release     the files for Databricks
```
