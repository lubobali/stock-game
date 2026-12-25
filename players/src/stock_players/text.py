"""What every AI gets each day. All AIs get exactly the same."""

import json
from datetime import date, timedelta
from fractions import Fraction
from hashlib import sha256

from stock_engine.play import Order, play_day
from stock_engine.portfolio import Portfolio
from stock_engine.rounding import round_half_away

from stock_players.answer import SCHEMA
from stock_players.levels import FIRST_DAY, LAST_DAY, SLOTS, Clue, History, Level
from stock_players.past import CHANGES, Row

MAX_TOKENS = 16_000

RULES = """You play a trading game against other players. You start with $10,000 in cash and no \
shares. The game has 30 trading days. The player with the most money on day 30 wins. Equal totals \
are a tie.

There are five stocks, called A, B, C, D and E. The prices are real daily closing prices from the \
past, adjusted for stock splits. You see the prices up to today, never a later one.

Rules
- You trade on days 1 through 29. On each of these days you can buy or sell any of the five \
stocks, or wait. Every order uses today's price.
- Shares are positive whole numbers, with at most one order for each stock per day.
- Sells happen before buys, so money from today's sells can pay for today's buys.
- You can't spend more cash than you have. You can't sell more shares than you had at the start \
of the day.
- There are no fees, taxes, dividends or loans. You can keep cash, and you never have to buy.
- On day 30 there is no trading. Your total is counted: cash plus all shares at the prices of \
day 30.
- If one order breaks a rule, all your orders of that day are ignored and you wait.

The older prices
- Weekly prices: the last closing price of each week, for the rest of the last 252 trading days.
- Monthly prices: the last closing price of each month, for everything before that. In some games \
this history is longer than in others.
- The first and last week or month of a section may be incomplete. Then you see the last closing \
price that belongs to that section.
- Changes: today's price compared with the price 5 trading days ago (1W), 1 month, 3 months, 1 \
year and 5 years ago, and with the first price of the history (MAX). They use all daily prices, \
including prices that you don't see. MAX starts at the earliest daily price, not at the first \
monthly price. N/A means that the history is too short.

The clues
- low and high: the lowest and highest closing price of the last 252 trading days, with today. The \
place is where today's price is between them: 0% is the low, 100% is the high. \
It is rounded to the nearest whole percent.
- activity: today's trading volume compared with the average of the 30 trading days before. 2.00x \
means twice as busy. N/A means that this average is zero.
- risk: the average of the last 30 daily changes in percent, without the minus signs. Low is \
under 1%, medium is 1% to 2.5%, high is over 2.5%. The word uses the exact number, not the \
rounded one.

Choose your orders for today. You may trade several stocks on the same day.

Answer only with JSON that has two fields, "orders" and "why". "orders" is a list. Each order has \
"stock" (A, B, C, D or E), "side" (buy or sell) and "shares". Write shares with digits only, \
without a decimal point or an exponent. To wait, give an empty list. Always include "why", and \
keep it short. An answer in another form, or one that is cut off because it is too long, counts \
as a wait."""


def question(level: Level, day: int, portfolio: Portfolio) -> str:
    """Only rows up to `day` are used, so no later number can be in the text."""
    if not 1 <= day < LAST_DAY or portfolio.next_day != day:
        raise ValueError(f"there is no question for day {day} with this portfolio")
    table = [
        " | ".join([str(d), *(dollars(level.cents[d, slot]) for slot in SLOTS)])
        for d in range(FIRST_DAY, day + 1)
    ]
    past = level.past(day)
    changes = [
        f"{slot}: {', '.join(map(_change, CHANGES, found))}"
        for slot, found in zip(SLOTS, past.changes, strict=True)
    ]
    prices = {slot: level.cents[day, slot] for slot in SLOTS}
    clues = [f"{slot}: {_clue(level.clues[day, slot], prices[slot])}" for slot in SLOTS]
    held = [
        f"{h.stock}: {h.shares} share{'' if h.shares == 1 else 's'}, "
        f"worth ${dollars(h.shares * prices[h.stock])}"
        for h in portfolio.holdings
        if h.shares
    ]
    return "\n".join(
        [
            f"Today is day {day} of {LAST_DAY}.",
            "",
            "Monthly prices in dollars, the oldest first.",
            *_rows(past.monthly),
            "",
            "Weekly prices in dollars after that, the oldest first.",
            *_rows(past.weekly),
            "",
            "Daily closing prices in dollars after that. Day 1 is the first day of the game, "
            "day 0 is the trading day before it.",
            " | ".join(["day", *SLOTS]),
            *table,
            "",
            "Changes up to today",
            *changes,
            "",
            "Clues for today",
            *clues,
            "",
            "What you own",
            f"Cash: ${dollars(portfolio.cash)}",
            *(held or ["No shares"]),
            f"Total: ${dollars(portfolio.total(prices))}",
        ]
    )


def dollars(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


def hundredths(number: int) -> str:
    return f"{'-' if number < 0 else ''}{dollars(abs(number))}"


def _rows(rows: tuple[Row, ...]) -> list[str]:
    """Without a number for the week or month, so nobody counts them and calls it a date."""
    return [" | ".join(SLOTS), *(" | ".join(map(dollars, row)) for row in rows)]


def _change(name: str, change: int | None) -> str:
    return f"{name} {'N/A' if change is None else f'{hundredths(change)}%'}"


def _clue(clue: Clue, today: int) -> str:
    size = clue.high - clue.low
    place = f"{round_half_away(Fraction(100 * (today - clue.low), size))}%" if size else "flat"
    activity = "N/A" if clue.activity is None else f"{hundredths(clue.activity)}x"
    return (
        f"low {dollars(clue.low)}, high {dollars(clue.high)}, place {place}, "
        f"activity {activity}, risk {hundredths(clue.risk)}% ({clue.risk_word})"
    )


def request(text: str) -> dict:
    """Everything that is the same for all AIs. No tools: this is the thinking-only game."""
    return {
        "messages": [{"role": "system", "content": RULES}, {"role": "user", "content": text}],
        "max_tokens": MAX_TOKENS,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "orders", "strict": True, "schema": SCHEMA},
        },
    }


def version() -> str:
    """Changes with the rules, the form of the question and every setting."""
    days = range(FIRST_DAY, LAST_DAY + 1)
    old = 6 * 366  # More than 5 years, so every change has a number
    level = Level(
        0,
        {(day, slot): 100 for day in days for slot in SLOTS},
        {(day, slot): Clue(1, 2, 300, 4, 5, "low") for day in days if day >= 1 for slot in SLOTS},
        History(
            tuple(date(2001, 1, 1) + timedelta(n) for n in range(old)),
            tuple((100 + max(0, old - len(days) - n),) * len(SLOTS) for n in range(old)),
        ),
    )
    orders = [Order("A", "buy", 1), Order("B", "buy", 2)]
    with_shares = play_day(level.game(), level.start(), day=1, orders=orders).portfolio
    samples = [question(level, 1, level.start()), question(level, 2, with_shares)]
    content = json.dumps([request(sample) for sample in samples], sort_keys=True)
    return sha256(content.encode()).hexdigest()[:12]
