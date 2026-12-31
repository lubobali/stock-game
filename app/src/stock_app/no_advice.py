"""Harmless words can still make advice: "Put all your money in this stock". This finds it.

A list of bad sentences would always miss one. So a sentence of the AI needs a fact that was
checked, or it is one of the few sentences here. And no sentence may tell the player what to do.
In a text <0> is a stock and <d5> is a day.
"""

import re
from collections.abc import Collection

STOCK, DAY = r"<\d+>", r"<d\d+>"
NUMBER = re.compile(r"(?<![<\d])(?<!<d)\$?\d")
# The sentences of the coach that need no number. claims.py checks if they are true.
FINE = re.compile(
    rf"(on {DAY},? )?you (said|answered|chose) {STOCK},? (but|while|and) the "
    rf"((right|correct) (answer|one|stock) was|joker wanted) {STOCK}"
    rf"|(on {DAY},? )?you (bought|sold) {STOCK}( and {STOCK})*( on {DAY})?"
    rf"|you (had|held|kept) {STOCK} (from {DAY} )?(to|until|up to) {DAY}"
    r"|(because )?you (never|did not|didn't) (bought|buy) (a|any) stocks?"
    r"(, (so )?your money (did not|didn't|could not) grow)?"
    r"|no stock was bought, so nothing changed for your money"
    r"|you (had|kept) (almost all|most) of (your|the) money (as|in) cash"
    r"|(almost all|most) of (your|the) money was (cash|in one stock)"
    r"|cash (does not|doesn't|did not|didn't) grow"
    r"(, so the money you kept did not (grow|increase))?"
    r"|((the|that|this|your) (wrong )?answer|that|it) (took your last life|cost you a life)"
    r"|(so )?(that|the|this)( (drop|loss))? hurt your (money|total)"
    r"|(so )?you did not make enough money"
    r"|(the )?bots had more money(, so you did not (reach|meet) the goal)?"
    rf"|(then |after that,? )?(it|{STOCK}) (rose|fell)( after that)?",
    re.IGNORECASE,
)
DO = (
    "buy|sell|invest|keep|hold|pick|trade|spread|wait|follow|leave|stay|start|stop|use|try|get|make"
)
PAST = "put|cut|let"  # "You put 90% into it" is about the past.
START = r"(?:^|[.!?:;,]\s*|\b(?:so|and|then|but|or|just|always|never|now|please)\s+)"
ORDER = re.compile(rf"{START}(?:{DO})\b", re.IGNORECASE)
ORDER_IN_PAST = re.compile(rf"^(?:(?!\byou\b).)*{START}(?:{PAST})\b", re.IGNORECASE)
PRAISE = re.compile(
    r"\b(good|great|best|right|perfect|nice|smart|cheap|better) "
    r"(time|moment|day|week|month|stock|stocks|deal|price|buy|move|idea|chance|one|way)\b"
    r"|\b(is|are|was|looks?|now) (\w+ )?(cheap|cheaper|great|solid)\b|\btime to\b"
    r"|\bfor you\b|\b(good|great|best|right|better) for\b",
    re.IGNORECASE,
)


def is_advice(sentence: str) -> bool:
    """It tells the player what to do, or it praises a stock. A true number makes it no better."""
    return any(one.search(sentence.strip()) for one in (ORDER, ORDER_IN_PAST, PRAISE))


def says_nothing(sentence: str, ours: Collection[str] = ()) -> bool:
    """No fact that was checked, and none of the sentences that need none. `ours` are true."""
    words = sentence.strip().rstrip(".!")
    if not words or NUMBER.search(words) or words.lower() in ours:
        return False
    return not FINE.fullmatch(words)
