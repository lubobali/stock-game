import hashlib
from datetime import date

from stock_prices.plan import load_plan
from stock_prices.rounds import pick_rounds


def test_the_plan_has_100_different_stocks() -> None:
    plan = load_plan()
    assert len(plan.stocks) == 100
    assert len(set(plan.stocks.values())) == 100


def test_the_seed_and_the_dates_never_changed() -> None:
    plan = load_plan()
    assert (plan.seed, plan.rounds) == (20261222, 100)
    assert (plan.first_day, plan.last_day) == (date(2016, 12, 1), date(2026, 11, 30))


def test_the_list_and_the_real_rounds_never_change() -> None:
    plan = load_plan()
    text = ",".join(plan.stocks)
    assert hashlib.sha256(text.encode()).hexdigest()[:16] == "e4ad2ba85ffa21a1"
    picks = pick_rounds(tuple(plan.stocks), 2_512, plan.seed, plan.rounds)
    assert picks[0].stocks == ("MAT", "SBUX", "CSCO", "HOG", "EBAY")
    text = ";".join(f"{p.number}:{','.join(p.stocks)}:{p.day_1}" for p in picks)
    assert hashlib.sha256(text.encode()).hexdigest()[:16] == "07827513e28cc690"
