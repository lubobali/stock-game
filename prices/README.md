# Prices

Gets real past prices, checks them and picks the rounds. The price files stay on my computer and are never in this repo.

1. **Before the download:** the 50 stocks, the dates and the random seed were saved in `src/stock_prices/plan.toml`. The code that picks the rounds was committed before the download too, and it never sees a price.
2. **Prices:** daily closing prices from Yahoo Finance, adjusted for stock splits but not for dividends, rounded once to whole cents.
3. **Checks:** it stops if there is a missing or double day, an impossible price or volume, a split that isn't in the old prices, or a year with too few or too many trading days. It never fills in a price.
4. **Rounds:** 100 random rounds, each with 5 stocks and 30 days.

| The most anyone could have made, starting with $10,000 | 100 rounds |
|---|---:|
| Lowest | $13,227.40 |
| Middle | $18,379.62 |
| Highest | $47,821.55 |

No round passes the $100,000 limit.

**Honest limits:** these companies are famous today, so most of them did well. Rounds can overlap in time. A year must have 250 to 253 trading days, so one day that is missing for all 50 stocks could stay hidden in a longer year.

```
./check.sh                                         every check, without Yahoo
uv run --locked python -m stock_prices download    only the files that are missing
uv run --locked python -m stock_prices check
uv run --locked python -m stock_prices totals
```
