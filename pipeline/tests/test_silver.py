import pytest
from market import Market
from pyspark.sql import SparkSession
from stock_prices.clean import to_cents
from stock_prices.tables import silver as silver_key

from stock_pipeline.silver import silver


def test_silver_is_equal_to_the_other_program(spark: SparkSession) -> None:
    market = Market(spark)
    rows = [tuple(row) for row in silver(market.bronze()).orderBy("stock", "date").collect()]
    assert rows == silver_key(market.key()).rows
    assert len(rows) == 6 * 300


@pytest.mark.parametrize(
    "price",
    [
        "0.01",
        "0.005",
        "10000.0",
        "1.005",
        "1.0049999",
        "28.954999923706055",
        "28.955",
        "1e2",
        "2.5e-1",
    ],
)
def test_a_price_becomes_the_same_cents_as_in_the_other_program(
    spark: SparkSession, price: str
) -> None:
    market = Market(spark)
    market.files = {"AAA": market.files["AAA"][:1]}
    market.files["AAA"][0]["Close"] = price
    assert silver(market.bronze()).collect()[0]["cents"] == to_cents(price)


@pytest.mark.parametrize(
    "price", ["", "0.0", "0.004", "abc", "nan", "-1.0", "1,5", " 5.0", "0x10", None]
)
def test_nonsense_becomes_empty_and_never_a_number(spark: SparkSession, price: str | None) -> None:
    market = Market(spark)
    market.files = {"AAA": market.files["AAA"][:1]}
    market.files["AAA"][0]["Close"] = price
    assert silver(market.bronze()).collect()[0]["cents"] is None
