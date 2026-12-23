# Prices

Gets real past prices, checks them and picks the rounds. The price files stay on my computer and are never in this repo.

1. **Before the download:** the first 50 stocks, the dates and the random seed were saved in `src/stock_prices/plan.toml`. The code that picks the rounds was committed before the download too, and it never sees a price.
2. **Prices:** daily closing prices from Yahoo Finance, adjusted for stock splits but not for dividends, rounded once to whole cents.
3. **Checks:** it stops if there is a missing or double day, an impossible price or volume, a close outside the range of the day, a split that isn't in the old prices, or a year with too few or too many trading days. It never fills in a price.
4. **Rounds:** 100 random rounds, each with 5 stocks and 30 days.

| The most anyone could have made, starting with $10,000 | 100 rounds |
|---|---:|
| Lowest | $13,602.92 |
| Middle | $17,012.97 |
| Highest | $44,364.26 |

No round passes the $100,000 limit.

**One change, made once:** the first version, a pilot, had 50 stocks. After we saw its 100 results (highest $47,821.55), we added 50 more stocks for more variety and picked the rounds again with the same seed. Each group of stocks was committed before its own download. No AI had played yet, and nothing was public.

**Honest limits:** these companies are famous today, so most of them did well. Rounds can overlap: sometimes a stock comes back with a few of the same days. The dates are hidden in the game, but the seed is public, so someone who really wants to can find them. A year must have 250 to 253 trading days, so one day that is missing for all stocks could stay hidden in a longer year.

```
./check.sh                                         every check, without Yahoo
uv run --locked python -m stock_prices download    only the files that are missing
uv run --locked python -m stock_prices check
uv run --locked python -m stock_prices totals
```
