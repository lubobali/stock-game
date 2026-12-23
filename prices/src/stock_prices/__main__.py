"""python -m stock_prices download     get the prices that are not on this computer yet
python -m stock_prices check        run every check on the saved prices
python -m stock_prices totals       calculate the perfect total of every round
python -m stock_prices key          write the complete answer key (stays on this computer)
python -m stock_prices release      put the files for Databricks into one folder
"""

import sys
from pathlib import Path

from stock_engine.best import BestPlay

from stock_prices import tables
from stock_prices.download import download_all
from stock_prices.load import load_prices
from stock_prices.plan import Plan, load_plan
from stock_prices.release import make_release
from stock_prices.report import save, summary
from stock_prices.rounds import pick_rounds
from stock_prices.totals import all_answers, all_totals, to_round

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
    elif command == "key":
        _key(plan)
    elif command == "release":
        _release(plan)
    else:
        sys.exit(__doc__)


def _totals(plan: Plan) -> None:
    prices = load_prices(plan, FOLDER)
    picks = pick_rounds(tuple(plan.stocks), len(prices.days), plan.seed, plan.rounds)
    answers = all_totals([to_round(prices, pick) for pick in picks], WORKERS)
    save(DATA / "perfect_totals.csv", picks, answers, prices.days)
    print(summary(answers))


def _key(plan: Plan) -> None:
    prices = load_prices(plan, FOLDER)
    picks = pick_rounds(tuple(plan.stocks), len(prices.days), plan.seed, plan.rounds)
    games = [to_round(prices, pick) for pick in picks]
    answers = all_answers(games, WORKERS)
    best = [answer for answer in answers if isinstance(answer, BestPlay)]
    if len(best) < len(answers):
        sys.exit(f"{len(answers) - len(best)} rounds are too big")
    totals = [(p.number, b.round_id, b.limit, b.total) for p, b in zip(picks, best, strict=True)]
    key = {
        "silver": tables.silver(prices),
        "levels": tables.levels(picks, plan.stocks, prices.days),
        "level_prices": tables.level_prices(picks, prices),
        "level_clues": tables.level_clues(picks, prices),
        "perfect_answers": tables.Table(("level", "round_id", "limit", "total"), totals),
        "perfect_orders": tables.perfect_orders(picks, games, best),
    }
    for name, table in key.items():
        tables.write(DATA / "key" / f"{name}.csv", table)
        print(f"{name}: {len(table.rows)} rows")


def _release(plan: Plan) -> None:
    prices = load_prices(plan, FOLDER)
    picks = pick_rounds(tuple(plan.stocks), len(prices.days), plan.seed, plan.rounds)
    lists = {
        "levels": tables.levels(picks, plan.stocks, prices.days),
        "stocks": tables.Table(("stock", "name"), sorted(plan.stocks.items())),
        "trading_days": tables.Table(("date",), [(day,) for day in prices.days]),
    }
    engine = (DATA.parent / "ENGINE_FINGERPRINT").read_text("utf-8").strip()
    release = make_release(FOLDER, list(plan.stocks), lists, engine, DATA / "releases")
    print(release.name)
    if release.name != (DATA.parent / "prices" / "release.txt").read_text("utf-8").strip():
        sys.exit("This is not the approved release in release.txt.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) == 2 else "")
