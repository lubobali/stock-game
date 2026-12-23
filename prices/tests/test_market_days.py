from datetime import date

import pytest

from stock_prices.clean import BadPriceError
from stock_prices.market_days import check_market_days

# Checked by hand: Christmas Eve 2018 was a Monday, and the market was open for half a day.
CHRISTMAS = [date(2018, 12, day) for day in (20, 21, 24, 26, 27)]


def test_real_trading_days_are_fine() -> None:
    check_market_days(CHRISTMAS)


@pytest.mark.parametrize(
    "closed",
    [
        date(2018, 12, 25),
        date(2018, 12, 5),  # A day of mourning. No calendar rule knows it.
        date(2025, 1, 9),  # The same again.
        date(2021, 7, 5),  # The 4th of July was a Sunday.
    ],
)
def test_a_day_when_the_market_was_closed_is_refused(closed: date) -> None:
    with pytest.raises(BadPriceError, match=f"closed on {closed}"):
        check_market_days([closed])


def test_a_missing_trading_day_is_found() -> None:
    with pytest.raises(BadPriceError, match="open on 2018-12-24"):
        check_market_days([day for day in CHRISTMAS if day.day != 24])
