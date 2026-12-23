"""Read the saved files and run every check."""

from pathlib import Path

from stock_prices.clean import BadPriceError, Prices, check_full_years, clean
from stock_prices.download import read_file
from stock_prices.market_days import check_market_days
from stock_prices.plan import Plan


def load_prices(plan: Plan, folder: Path) -> Prices:
    prices = clean({stock: read_file(folder / f"{stock}.csv") for stock in plan.stocks})
    if (prices.days[0], prices.days[-1]) != (plan.first_day, plan.last_day):
        raise BadPriceError("the first or last day is not the planned one")
    check_full_years(prices.days, plan.first_day, plan.last_day)
    check_market_days(prices.days)
    return prices
