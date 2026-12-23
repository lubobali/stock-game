from datetime import date

import pytest
from market import Row, rows, weekdays

from stock_prices.clean import BadPriceError, check_full_years, clean, to_cents

DAYS = weekdays(10)


def market() -> dict[str, list[Row]]:
    return {"AAA": rows(DAYS), "BBB": rows(DAYS, "20.5")}


@pytest.mark.parametrize(
    ("text", "cents"),
    [
        ("120.998", 12_100),
        ("0.01", 1),
        ("10000.0", 1_000_000),
        ("1.005", 101),
        ("1.0049999", 100),
        ("28.954999923706055", 2_895),
        ("28.955", 2_896),
    ],
)
def test_prices_become_the_nearest_whole_cent(text: str, cents: int) -> None:
    assert to_cents(text) == cents


@pytest.mark.parametrize(
    "text",
    [
        "",
        "nan",
        "inf",
        "-inf",
        "0.0",
        "0.004",
        "-5.0",
        "10000.01",
        "abc",
        "1_000",
        "1.004" + "9" * 30,
    ],
)
def test_an_impossible_price_is_refused(text: str) -> None:
    with pytest.raises(BadPriceError):
        to_cents(text)


def test_good_data_passes() -> None:
    prices = clean(market())
    assert prices.days == tuple(DAYS)
    assert prices.cents == {"AAA": (10_000,) * 10, "BBB": (2_050,) * 10}
    assert prices.volume == {"AAA": tuple(range(1_000, 1_010)), "BBB": tuple(range(1_000, 1_010))}


def test_no_stocks_is_refused() -> None:
    with pytest.raises(BadPriceError):
        clean({})


@pytest.mark.parametrize("stock", ["AAA", "BBB"])
@pytest.mark.parametrize("missing", [0, 4, 9])
def test_a_missing_day_is_found(stock: str, missing: int) -> None:
    data = market()
    del data[stock][missing]
    with pytest.raises(BadPriceError, match=f"{stock}.*{DAYS[missing]}"):
        clean(data)


def test_a_duplicate_day_is_found() -> None:
    data = market()
    data["BBB"].insert(4, dict(data["BBB"][4]))
    with pytest.raises(BadPriceError, match="BBB"):
        clean(data)


def test_days_in_the_wrong_order_are_found() -> None:
    data = market()
    data["AAA"][3], data["AAA"][4] = data["AAA"][4], data["AAA"][3]
    with pytest.raises(BadPriceError, match="AAA"):
        clean(data)


@pytest.mark.parametrize("close", ["", "nan", "0.0", "-1.0", "10000.01"])
def test_a_bad_price_names_the_stock_and_the_day(close: str) -> None:
    data = market()
    data["BBB"][6]["Close"] = close
    with pytest.raises(BadPriceError, match=f"BBB.*{DAYS[6]}"):
        clean(data)


@pytest.mark.parametrize("volume", ["-1", "", "nan", "1.5", "0"])
def test_a_bad_volume_is_found(volume: str) -> None:
    data = market()
    data["AAA"][2]["Volume"] = volume
    with pytest.raises(BadPriceError, match=f"AAA.*{DAYS[2]}"):
        clean(data)


@pytest.mark.parametrize(
    ("before", "after", "split"),
    [("1200.0", "121.0", "10.0"), ("100.0", "51.0", "2.0"), ("5.0", "39.0", "0.125")],
)
def test_a_split_that_is_not_in_the_prices_is_found(before: str, after: str, split: str) -> None:
    data = market()
    for number, row in enumerate(data["AAA"]):
        row["Close"] = before if number < 5 else after
    data["AAA"][5]["Stock Splits"] = split
    with pytest.raises(BadPriceError, match=f"AAA.*{DAYS[5]}.*split"):
        clean(data)


@pytest.mark.parametrize("split", ["10.0", "2.0", "0.125"])
def test_a_split_that_is_already_in_the_prices_passes(split: str) -> None:
    data = market()
    data["AAA"][5]["Stock Splits"] = split
    data["AAA"][5]["Close"] = "104.0"
    clean(data)


def test_a_full_year_must_have_a_normal_number_of_days() -> None:
    good = weekdays(260)
    year = [day for day in good if day.year == 2017]
    check_full_years((*tuple(year[:251]), date(2018, 1, 2)), date(2017, 1, 1), date(2018, 1, 2))
    with pytest.raises(BadPriceError, match="2017"):
        check_full_years(tuple(year[:249]), date(2017, 1, 1), date(2017, 12, 31))
    with pytest.raises(BadPriceError, match="2017"):
        check_full_years(tuple(year[:254]), date(2017, 1, 1), date(2017, 12, 31))


def test_a_year_that_is_completely_missing_is_found() -> None:
    with pytest.raises(BadPriceError, match="2017"):
        check_full_years((), date(2017, 1, 1), date(2017, 12, 31))


def test_a_part_of_a_year_is_not_counted() -> None:
    check_full_years(tuple(DAYS), date(2016, 12, 1), date(2017, 11, 30))


@pytest.mark.parametrize(("column", "value"), [("High", "99.98"), ("Low", "100.02")])
def test_a_close_outside_the_range_of_the_day_is_found(column: str, value: str) -> None:
    data = market()
    data["AAA"][3][column] = value
    with pytest.raises(BadPriceError, match=f"AAA.*{DAYS[3]}.*range"):
        clean(data)


@pytest.mark.parametrize("split", ["nan", "inf", "-2.0", ""])
def test_a_split_that_is_not_a_number_is_found(split: str) -> None:
    data = market()
    data["AAA"][3]["Stock Splits"] = split
    with pytest.raises(BadPriceError, match=f"AAA.*{DAYS[3]}.*split"):
        clean(data)
