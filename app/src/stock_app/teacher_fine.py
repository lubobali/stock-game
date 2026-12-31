"""What the teacher may say without one of our true pieces. Everything else needs one.

<A> is the right stock and <B> the one of the player. A sentence comes as its words with one space
between them. Kind words like "nice try" are only "try" here.
"""

import re
from collections.abc import Collection

NOT = r"(?:not|no|never|didn't|doesn't|isn't|wasn't|don't|neither|instead|rather)"
FITS = r"(?:fits?|match(?:es|ed|ing)?|meets?)"
FIT_IT = rf"{FITS}( the (question|condition|chart|pattern))?"
THE_ONE = r"the right (stock|choice|pick|one|answer)"
KIND = (
    r"(yes ,? ?)?((so )?close|(that was )?(a )?((nice|good|great|fair|very|close) )*(try|guess))"
    r"( , (but )?you were (very )?close)?"
)
FINE = re.compile(
    rf"{KIND}"
    r"|(this|that) (one|question) was tricky( , because the question has two parts)?"
    rf"|(so |and )?((that's|that is|which is) why )?(it (was|is) )?<A>"
    rf"( (is|was) {THE_ONE}| {FIT_IT})?( (and|but|while|,)( (and|but|while))? <B> does not)?"
    rf"|{KIND} , but <B> does not fit"
    r"|(so )?<A> (is|was) the one that turned around"
    r"|(so )?<B> does not fit( the question)?"
    r"|(but )?<B> (is|was|looked like) (a )?(try|(\w+ )?guess)",
    re.IGNORECASE,
)
# A sentence with a word like "rose" or "less" was checked against the facts.
ABOUT_YOU = re.compile(r"\b(you|your|yours|you're|you'd|put|time)\b", re.IGNORECASE)
COST_YOU = re.compile(r"\b(cost|costs|made) you\b", re.IGNORECASE)
YOU_WERE_RIGHT = re.compile(
    rf"\b(you|your|you're)\b(?!.*\b{NOT}\b).*\b(right|correct|{FITS})\b", re.IGNORECASE
)
OTHER_IS_RIGHT = re.compile(
    rf"<B>(?!.*\b{NOT}\b)[^<]*\b(right|correct|{FITS})\b(?! (first|one|only|part))", re.IGNORECASE
)
FOR_YOU = re.compile(
    r"\bfor (you|your)\b|\bput\b|\byour (money|shares?)\b|\btime to\b|\b(good|right) time\b",
    re.IGNORECASE,
)


def wrong_words(sentence: str, checked: bool, ours: Collection[str]) -> str | None:
    """One word for what is wrong. `checked`: a word in it was compared with the facts."""
    if sentence.lower() in ours:
        return None
    if FOR_YOU.search(sentence):
        return "advice"
    if YOU_WERE_RIGHT.search(sentence) or OTHER_IS_RIGHT.search(sentence):
        return "right"
    if not sentence or "{" in sentence or FINE.fullmatch(sentence):
        return None
    if checked and re.search("<[ABC]>", sentence):
        return "advice" if ABOUT_YOU.search(COST_YOU.sub("", sentence)) else None
    return None if checked and "both" in sentence.lower() else "empty words"
