"""All prices of one stock, from the first saved day up to today in the game. Never a later one.

The question to the database stops at today's date, so no later price is even read.
"""

from datetime import date

import psycopg

from stock_app.buttons import Button, buttons_on
from stock_app.position import Position
from stock_app.strict import Strict

HISTORY = """
SELECT price.date, price.cents, price.volume
FROM market.levels AS level
JOIN market.history_of AS link ON link.prices = level.version
JOIN market.level_prices AS today USING (version, level, slot)
JOIN market.price_history AS price
    ON price.version = link.history AND price.stock = level.stock AND price.date <= today.date
WHERE level.version = %s AND level.level = %s AND level.slot = %s AND today.day = %s
ORDER BY price.date
"""


class History(Strict):
    level: int
    day: int
    slot: str
    dates: list[date]
    prices: list[int]
    volumes: list[int]
    buttons: list[Button]


def show_history(connection: psycopg.Connection, now: Position, slot: str) -> History:
    if now.finished:
        raise ValueError("this level is over")
    where = [now.versions.prices, now.level, slot, now.day]
    rows = connection.execute(HISTORY, where).fetchall()
    dates, prices, volumes = ([row[column] for row in rows] for column in range(3))
    if not rows or prices[-1] != now.round.prices_on(now.day)[slot]:
        raise LookupError(f"level {now.level} has another history")
    return History(
        level=now.step,
        day=now.day,
        slot=slot,
        dates=dates,
        prices=prices,
        volumes=volumes,
        buttons=buttons_on(dates, prices),
    )
