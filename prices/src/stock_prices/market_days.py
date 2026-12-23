"""Compare our trading days with a separate calendar of the New York Stock Exchange.

All price files come from one source. If a day is wrong in all of them, only a second
source sees it.
"""

from collections.abc import Sequence
from datetime import date

import exchange_calendars

from stock_prices.clean import BadPriceError


def check_market_days(days: Sequence[date]) -> None:
    first, last = min(days), max(days)
    calendar = exchange_calendars.get_calendar(
        "XNYS", start=first.replace(month=1, day=1), end=last.replace(month=12, day=31)
    )
    open_days = {day.date() for day in calendar.sessions if first <= day.date() <= last}
    if closed := sorted(set(days) - open_days):
        raise BadPriceError(f"the market was closed on {closed[0]}")
    if missing := sorted(open_days - set(days)):
        raise BadPriceError(f"the market was open on {missing[0]}, but we have no prices")
