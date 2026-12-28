"""One tip after each explanation: how to read the number. Never what to buy or sell."""

from stock_app.cards import Kind

CARD_TIPS: dict[Kind, str] = {
    "price chart": "Go from dot to dot and ask only if it goes up or down.",
    "percent return": "In percent you can compare a cheap and an expensive stock.",
    "volatility": "Compare the move of today with the usual move of the same stock.",
    "bounce": "Read the month first, and then the last week.",
    "pullback": "Read the month first, and then the last week.",
    "uptrend": "Compare the price of today with each older price, one by one.",
    "concentration": "Look at your money in the stock, not at the price of one share.",
    "52-week low": "First find the prices that are near their lowest, then look at the last week.",
    "diversification": "Ask what each company sells.",
    "weekly return": "One big fall can be more than four small steps up.",
}
HINT_TIPS = {
    "calm": "A small daily move means a calm stock.",
    "high": "The smaller this number, the closer the price is to its high.",
    "busy": "1.0 is a usual day. A bigger number means a busier day.",
    "mine": "Many shares with a small move can count more than one share with a big move.",
}
MOVE_TIP = "Look at the sign first: up or down. Then compare the size."
TWO_TIP = "Use the first hint, and look at the second one only for the stocks that are left."
