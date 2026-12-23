"""The choices made before the download: stocks, dates, seed and number of rounds."""

import tomllib
from dataclasses import dataclass
from datetime import date
from importlib.resources import files


@dataclass(frozen=True)
class Plan:
    seed: int
    rounds: int
    first_day: date
    last_day: date
    stocks: dict[str, str]


def load_plan() -> Plan:
    return Plan(**tomllib.loads(files("stock_prices").joinpath("plan.toml").read_text("utf-8")))
