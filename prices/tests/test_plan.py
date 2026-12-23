from datetime import date

from stock_prices.plan import load_plan


def test_the_plan_has_50_different_stocks() -> None:
    plan = load_plan()
    assert len(plan.stocks) == 50
    assert len(set(plan.stocks.values())) == 50


def test_the_plan_is_the_one_we_chose_before_the_download() -> None:
    plan = load_plan()
    assert (plan.seed, plan.rounds) == (20261222, 100)
    assert (plan.first_day, plan.last_day) == (date(2016, 12, 1), date(2026, 11, 30))
