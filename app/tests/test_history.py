"""The player's buttons and the text of the AI bots must show the same numbers."""

import random
from datetime import date, timedelta

import pytest
from stock_players.past import CHANGES, past_on

from stock_app.history import buttons_on


@pytest.mark.parametrize("today", [date(2024, 2, 29), date(2023, 3, 31), date(2021, 12, 31)])
@pytest.mark.parametrize("length", [300, 1_304, 1_306, 2_000])
def test_the_buttons_have_the_numbers_of_the_ai_bots(today: date, length: int) -> None:
    dice = random.Random(length)
    days = [day for n in range(3_000) if (day := today - timedelta(n)).weekday() < 5]
    dates = sorted(days[:length])
    prices = [dice.randrange(900, 30_000) for _ in dates]
    found = {button.name: button.change for button in buttons_on(dates, prices)}
    (expected,) = past_on(dates, [(price,) for price in prices]).changes
    assert found == {
        name: change for name, change in zip(CHANGES, expected, strict=True) if change is not None
    }
    assert ("5Y" in found) == (length > 1_304)


def test_a_flat_price_is_no_change() -> None:
    dates = [date(2020, 1, 1) + timedelta(n) for n in range(800)]
    assert {button.change for button in buttons_on(dates, [500] * 800)} == {0}
