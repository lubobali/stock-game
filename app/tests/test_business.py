"""Which companies are in the same business. The source is the official industry of each company."""

from itertools import combinations

import pytest

from stock_app.business import ASKED, INDUSTRIES, SAME_FOR_MANY, alike, industry_of


def test_every_stock_of_the_game_has_one_industry() -> None:
    stocks = [stock for group in INDUSTRIES.values() for stock in group]
    assert len(stocks) == len(set(stocks)) == 99


def test_the_asked_industries_and_the_similar_ones_are_real() -> None:
    names = {name for _, name in INDUSTRIES}
    assert names >= ASKED
    for group in SAME_FOR_MANY:
        assert names >= group


def test_two_airlines_one_of_them_not_here() -> None:
    """The others are a bank, a drug company, a chip company and an oil company."""
    found = alike(["DAL", "JPM", "LLY", "NVDA", "XOM"])
    assert found["DAL"] == ["AAL", "LUV", "UAL"]
    assert "JPM" in found


@pytest.mark.parametrize(
    "stocks",
    [
        ["DAL", "UAL", "LLY", "NVDA", "XOM"],  # Two airlines: two right answers.
        ["DAL", "BA", "LLY", "NVDA", "XOM"],  # Boeing makes the planes.
        ["DAL", "EXPE", "LLY", "NVDA", "XOM"],  # Expedia sells the flights.
    ],
)
def test_a_similar_business_makes_it_unfair(stocks: list[str]) -> None:
    assert "DAL" not in alike(stocks)


def test_a_restaurant_beside_a_drink_is_not_asked() -> None:
    assert not {"MCD", "KO"} & set(alike(["MCD", "KO", "JPM", "NVDA", "VZ"]))


def test_medicine_beside_things_for_the_home_is_not_asked() -> None:
    """Johnson & Johnson sold both for a long time."""
    assert not {"LLY", "CL"} & set(alike(["LLY", "CL", "CAT", "NVDA", "VZ"]))


def test_unknown_stocks_are_never_asked() -> None:
    """A company that is not in the list could be in the same business."""
    assert alike(["DAL", "JPM", "LLY", "NVDA", "MADE1A"]) == {}


def test_exactly_one_stock_fits_every_company() -> None:
    """Counted in another way: the imagined company has the industry of only one of the five."""
    stocks = sorted(stock for group in INDUSTRIES.values() for stock in group)[::4]
    seen = 0
    for five in combinations(stocks, 5):
        for answer, others in alike(five).items():
            seen += 1
            for other in others:
                assert other not in five
                fits = [stock for stock in five if industry_of(stock) == industry_of(other)]
                assert fits == [answer]
    assert seen > 1_000
