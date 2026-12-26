"""A second program calculates every example again, in its own way, and compares.

check_library.py SOCKET_FOLDER       For the database of the local game. It only reads.
"""

import sys
from datetime import date, timedelta

import psycopg

SETS = "SELECT level, day, date FROM market.level_prices WHERE version = %s AND slot = 'A'"
COLUMNS = "today, week, month, year, calm, high, busy, after"


def _month_before(day: date, months: int) -> date:
    first = day.replace(day=1)
    for _ in range(months):
        first = (first - timedelta(1)).replace(day=1)
    last = (first + timedelta(32)).replace(day=1) - timedelta(1)
    return min(first + timedelta(day.day - 1), last)


def problems(connection: psycopg.Connection) -> tuple[int, list[str]]:
    """How many examples were checked, and what is wrong. The text never has a price."""
    [(version,)] = connection.execute("SELECT version FROM market.live").fetchall()
    played = {d for _, day, d in connection.execute(SETS, [version]) if 1 <= day <= 30}
    prices: dict[str, list[tuple[date, int, int]]] = {}
    for stock, *row in connection.execute(
        "SELECT stock, date, cents, volume FROM market.price_history WHERE version ="
        " (SELECT history FROM market.history_of WHERE prices = %s) ORDER BY stock, date",
        [version],
    ):
        prices.setdefault(stock, []).append(tuple(row))
    names = dict(
        connection.execute("SELECT stock, name FROM market.levels WHERE version = %s", [version])
    )
    wrong, there = [], set()
    saved = connection.execute(
        f"SELECT stock, name, date, ended, {COLUMNS} FROM market.examples WHERE prices = %s",
        [version],
    ).fetchall()
    places = {s: {row[0]: at for at, row in enumerate(rows)} for s, rows in prices.items()}
    for stock, name, day, ended, *numbers in saved:
        rows, at = prices[stock], places[stock][day]
        there.add((stock, day))
        shown = {row[0] for row in rows[at - 10 : at + 11]}
        if shown & played or len(shown) != 21 or rows[at + 10][0] != ended or names[stock] != name:
            wrong.append(f"{stock} {day}: a day or a name is wrong")
        exact = _numbers(rows, at)
        if any(abs(a - b) > 0.5001 + slack for (a, slack), b in zip(exact, numbers, strict=True)):
            wrong.append(f"{stock} {day}: a number is wrong")
    for stock in names:
        for at in range(252, len(prices[stock]) - 10):
            day = prices[stock][at][0]
            free = not {row[0] for row in prices[stock][at - 10 : at + 11]} & played
            a_year = prices[stock][0][0] <= _month_before(day, 12)
            if free and a_year and (stock, day) not in there:
                wrong.append(f"{stock} {day}: it is missing")
    return len(saved), wrong


def _numbers(rows: list[tuple[date, int, int]], at: int) -> list[tuple[float, float]]:
    """Exact, in tenths. The second number is for clues that are saved with rounding before."""
    day, now, volume = rows[at]

    def since(price: int) -> float:
        return 1000 * now / price - 1000

    def on(limit: date) -> int:
        return next(row[1] for row in reversed(rows[max(0, at - 300) : at + 1]) if row[0] <= limit)

    moves = [abs(rows[i][1] / rows[i - 1][1] - 1) for i in range(at - 29, at + 1)]
    usual = sum(row[2] for row in rows[at - 30 : at]) / 30
    return [
        (since(rows[at - 1][1]), 0),
        (since(rows[at - 5][1]), 0),
        (since(on(_month_before(day, 1))), 0),
        (since(on(_month_before(day, 12))), 0),
        (1000 * sum(moves) / 30, 0.05),
        (1000 - 1000 * now / max(row[1] for row in rows[at - 251 : at + 1]), 0),
        (10 * volume / usual, 0.05),
        (1000 * rows[at + 10][1] / now - 1000, 0),
    ]


if __name__ == "__main__":
    with psycopg.connect(host=sys.argv[1], dbname="postgres", user="game") as database:
        database.read_only = True
        count, wrong = problems(database)
    print(count, "examples checked,", len(wrong), "wrong", *wrong[:5], sep="\n")
    sys.exit(bool(wrong))
