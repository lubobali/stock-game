"""python -m stock_prices download     get the prices that are not on this computer yet
python -m stock_prices check        run every check on the saved prices
"""

import sys
from pathlib import Path

from stock_prices.download import download_all
from stock_prices.load import load_prices
from stock_prices.plan import load_plan

FOLDER = Path(__file__).parents[3] / "data" / "yahoo"


def main(command: str) -> None:
    plan = load_plan()
    if command == "download":
        download_all(plan.stocks, plan.first_day, plan.last_day, FOLDER)
        print(f"{len(list(FOLDER.glob('*.csv')))} files in {FOLDER}")
    elif command == "check":
        prices = load_prices(plan, FOLDER)
        print(f"All checks passed: {len(prices.cents)} stocks, {len(prices.days)} days each")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) == 2 else "")
