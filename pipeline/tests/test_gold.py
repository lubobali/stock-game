from fractions import Fraction

import pytest
from market import DAYS, PICKS, Market
from pyspark.sql import SparkSession
from stock_prices.clues import clues_on
from stock_prices.tables import level_clues as clues_key
from stock_prices.tables import level_prices as prices_key

from stock_pipeline.gold import clues, level_clues, level_prices
from stock_pipeline.silver import silver


def test_level_prices_are_equal_to_the_other_program(spark: SparkSession) -> None:
    market = Market(spark)
    table = level_prices(silver(market.bronze()), market.levels())
    rows = [tuple(row) for row in table.orderBy("level", "slot", "day").collect()]
    assert rows == prices_key(PICKS, market.key()).rows
    assert len(rows) == 2 * 5 * 281


def test_level_clues_are_equal_to_the_other_program(spark: SparkSession) -> None:
    market = Market(spark)
    table = level_clues(level_prices(silver(market.bronze()), market.levels()))
    rows = [tuple(row) for row in table.orderBy("level", "slot", "day").collect()]
    assert rows == clues_key(PICKS, market.key()).rows
    assert len(rows) == 2 * 5 * 30


@pytest.mark.parametrize("day", [1, 15, 29])
def test_changing_every_later_day_never_changes_the_clues(spark: SparkSession, day: int) -> None:
    normal, changed = Market(spark), Market(spark)
    after = PICKS[0].day_1 + day - 1
    for lines in changed.files.values():
        for row in lines[after + 1 :]:
            row.update({"Close": "7.0", "High": "8.0", "Low": "6.0", "Volume": "5"})
    until = f"level = 1 AND day <= {day}"
    tables = [level_clues(level_prices(silver(m.bronze()), m.levels())) for m in (normal, changed)]
    visible = [table.where(until).orderBy("slot", "day").collect() for table in tables]
    assert visible[0] == visible[1]
    assert len(visible[0]) == 5 * day
    assert tables[0].where("level = 1").exceptAll(tables[1]).count() > 0


FLAT = [10_000] * 252
# The average risk in percent, and on which side of it the prices are.
NEAR = [(Fraction(n, 200), side) for n in (1, 200, 201, 500) for side in (-1, 1)]


def near(border: Fraction, side: int) -> list[int]:
    """Prices with an average risk that is as close as possible to the border, but not on it."""
    target, best = border * 30 / 100, None
    for old in range(500_000, 500_060):
        for new in range(old, old + 60):
            rest = (target - Fraction(new - old, old)) * new
            last = new + (int(rest) if side < 0 else int(rest) + 1)
            gap = abs(Fraction(new - old, old) + Fraction(last - new, new) - target)
            if gap and last <= 1_000_000 and (best is None or gap < best[0]):
                best = gap, [*[old] * 250, new, last]
    assert best is not None
    return best[1]


@pytest.mark.parametrize(
    ("cents", "volume"),
    [
        ([*FLAT[:-1], 12_999], [100] * 252),  # Risk is shown as 1.00%, but it is low.
        ([*FLAT[:-1], 13_000], [100] * 252),  # Exactly 1%
        ([*FLAT[:-1], 17_500], [100] * 252),  # Exactly 2.5%
        ([*FLAT[:-1], 17_501], [100] * 252),
        ([*FLAT[:-6], 20_000, 1, 2, 3, 4, 19_999], [100] * 252),  # -0.005% is shown as -0.01%
        ([3] * 222 + [3, 4] * 15, [1] * 252),  # Thirds, which no decimal number can hold
        # 20% and three times 3.333...% are exactly 30%, so the risk is exactly 1%: medium.
        ([22_500] * 248 + [27_000, 27_900, 28_830, 29_791], [100] * 252),
        # Two rises that are together less than 0.000001% away from a border.
        *[(near(*border), [100] * 252) for border in NEAR],
        # 1.00499999...x and 1.005x
        (FLAT, [*[10_000_000] * 250, 10_000_001, 10_050_000]),
        (FLAT, [*[10_000_000] * 251, 10_050_000]),
        # 25.7142...x: one more in the calculation and it would be rounded up.
        (FLAT, [*[100] * 221, *[0] * 23, *[1] * 7, 6]),
        # The biggest possible jumps
        ([1] * 251 + [1_000_000], [100] * 252),
        ([1, 1_000_000] * 126, [100] * 252),
        (FLAT, [*[100] * 221, *[0] * 30, 5]),  # No volume before
        (FLAT, [*[100] * 251, 0]),
        ([1_000_000] * 251 + [1], [10**12] * 252),
    ],
)
def test_the_borders_are_equal_to_the_exact_fractions(
    spark: SparkSession, cents: list[int], volume: list[int]
) -> None:
    rows = [(1, "A", n - 250, DAYS[n], cents[n], volume[n]) for n in range(1, 252)]
    rows.insert(0, (1, "A", -250, DAYS[0], cents[0], volume[0]))
    table = spark.createDataFrame(
        rows, "level int, slot string, day int, date date, cents int, volume long"
    )
    found = clues(table).where("day = 1").collect()
    assert len(found) == 1
    assert tuple(found[0])[3:] == tuple(vars(clues_on(cents, volume)).values())
