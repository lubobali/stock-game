from datetime import date

from stock_prices.plan import load_plan


def test_the_plan_has_100_different_stocks() -> None:
    plan = load_plan()
    assert len(plan.stocks) == 100
    assert len(set(plan.stocks.values())) == 100


def test_the_seed_and_the_dates_never_changed() -> None:
    plan = load_plan()
    assert (plan.seed, plan.rounds) == (20261222, 100)
    assert (plan.first_day, plan.last_day) == (date(2016, 12, 1), date(2026, 11, 30))
