"""Made-up prices for the tests."""

from datetime import date, timedelta

Row = dict[str, str]


def weekdays(count: int, first: date = date(2017, 1, 2)) -> list[date]:
    days = [first + timedelta(days=n) for n in range(count * 2)]
    return [day for day in days if day.weekday() < 5][:count]


def rows(days: list[date], close: str = "100.0") -> list[Row]:
    return [
        {
            "Date": day.isoformat(),
            "Close": close,
            "High": "10000.0",
            "Low": "0.01",
            # Changed for dividends too, so our code must never use it.
            "Adj Close": "1.0",
            "Volume": str(1000 + number),
            "Stock Splits": "0.0",
        }
        for number, day in enumerate(days)
    ]
