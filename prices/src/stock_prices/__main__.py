"""python -m stock_prices download     get the prices that are not on this computer yet
python -m stock_prices check        run every check on the saved prices
python -m stock_prices totals       calculate the perfect total of every round
"""

import csv
import sys
from pathlib import Path

from stock_prices.download import download_all
from stock_prices.load import load_prices
from stock_prices.plan import Plan, load_plan
from stock_prices.rounds import pick_rounds
from stock_prices.totals import all_totals, to_round

DATA = Path(__file__).parents[3] / "data"
FOLDER = DATA / "yahoo"
WORKERS = 5


def main(command: str) -> None:
    plan = load_plan()
    if command == "download":
        download_all(plan.stocks, plan.first_day, plan.last_day, FOLDER)
        print(f"{len(list(FOLDER.glob('*.csv')))} files in {FOLDER}")
    elif command == "check":
        prices = load_prices(plan, FOLDER)
        print(f"All checks passed: {len(prices.cents)} stocks, {len(prices.days)} days each")
    elif command == "totals":
        _totals(plan)
    else:
        sys.exit(__doc__)


def _totals(plan: Plan) -> None:
    prices = load_prices(plan, FOLDER)
    picks = pick_rounds(tuple(plan.stocks), len(prices.days), plan.seed, plan.rounds)
    answers = all_totals([to_round(prices, pick) for pick in picks], WORKERS)
    with (DATA / "perfect_totals.csv").open("w", encoding="utf-8", newline="") as file:
        table = csv.writer(file)
        table.writerow(["round", "stocks", "day_1", "round_id", "limit", "total_cents", "seconds"])
        for pick, answer in zip(picks, answers, strict=True):
            day_1 = prices.days[pick.day_1]
            stocks = " ".join(pick.stocks)
            row = [answer.round_id, answer.limit, answer.total, f"{answer.seconds:.1f}"]
            table.writerow([pick.number, stocks, day_1, *row])
    totals = sorted(answer.total for answer in answers if answer.total is not None)
    print(f"{len(answers)} rounds, {len(answers) - len(totals)} too big")
    if totals:
        low, middle, high = (totals[n] / 100 for n in (0, len(totals) // 2, -1))
        print(f"lowest ${low:,.2f}, middle ${middle:,.2f}, highest ${high:,.2f}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) == 2 else "")
