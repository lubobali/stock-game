from pathlib import Path

import pytest
from market import Market
from pyspark.sql import SparkSession
from stock_prices.clean import to_cents
from stock_prices.tables import silver as silver_key

from stock_pipeline.silver import bronze, silver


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
    "price",
    [
        "",
        "0.0",
        "0.004",
        "10000.001",  # Rounded it would be exactly the highest price.
        "0.0149999999999999999999999",  # More digits than a real price has
        "1e99",
        "abc",
        "nan",
        "-1.0",
        "1,5",
        " 5.0",
        "0x10",
        None,
    ],
)
def test_nonsense_becomes_empty_and_never_a_number(spark: SparkSession, price: str | None) -> None:
    market = Market(spark)
    market.files = {"AAA": market.files["AAA"][:1]}
    market.files["AAA"][0]["Close"] = price
    assert silver(market.bronze()).collect()[0]["cents"] is None


def test_the_files_are_read_line_by_line(spark: SparkSession, tmp_path: Path) -> None:
    market = Market(spark)
    market.write(tmp_path)
    found = bronze(spark, str(tmp_path / "prices"))
    assert found.columns == market.bronze().columns
    assert found.exceptAll(market.bronze()).count() == 0
    assert found.count() == 6 * 300


@pytest.mark.parametrize("line", ["2018-03-14,1,2", "2018-03-14,1,1,1,1,1,1,0,0,surprise"])
def test_a_line_with_too_few_or_too_many_parts_is_kept_and_marked(
    spark: SparkSession, tmp_path: Path, line: str
) -> None:
    market = Market(spark)
    market.write(tmp_path)
    with (tmp_path / "prices" / "CCC.csv").open("a") as file:
        file.write(line + "\n")
    bad = bronze(spark, str(tmp_path / "prices")).where("_rescued_data IS NOT NULL").collect()
    assert [(row["_rescued_data"], row["file"]) for row in bad] == [(line, "CCC.csv")]


def test_a_file_with_other_columns_stops(spark: SparkSession, tmp_path: Path) -> None:
    market = Market(spark)
    market.write(tmp_path)
    file = tmp_path / "prices" / "CCC.csv"
    file.write_text(file.read_text().replace("Open,High", "High,Open", 1))
    with pytest.raises(Exception, match="header"):
        bronze(spark, str(tmp_path / "prices")).collect()


def test_no_saved_column_has_a_space(spark: SparkSession) -> None:
    assert not [name for name in Market(spark).bronze().columns if " " in name]
