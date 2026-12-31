"""The words that the AI may use between our true pieces, besides the words of the question.

Advice, promises and guesses are not here: should, will, could, next time, maybe. Neither are lives
and levels. The list was made from practice answers, never from the locked cases.
"""

import re

KNOWN = re.compile(
    "a|about|actually|after|again|all|almost|already|also|although|among|an|and|another|any|are"
    "|around|as|asked|at|away|because|been|before|being|between|both|but|by|chart|choice|chose"
    "|clearly|close|combination|company|condition|conditions|criteria|described|did|didn't|different"
    "|does|doesn't|each|either|enough|even|exactly|far|first|fit|fits|for|from|full|group|guess|guessed|had|has"
    "|have|here|his|how|however|i|in|instead|into|is|isn't|it|it's|its|itself|just|kept|like"
    "|line|little|long|look|looked|looking|looks|match|matched|matches|matching|meet|meets|much"
    "|neither|never|nice|no|normal|not|of|on|one|ones|only|opposite|or|other|others|our|out"
    "|over|part|parts|path|pattern|pick|picked|question|quite|rather|really|right|said|same|second|see|shape"
    "|share|shares|requirement|requirements|surprise|surprising|seemed|seems|side|similar|simply|since|so|still|stock|stock's|stocks|story|such|than|that"
    "|that's|the|their|them|then|there|these|they|this|those|though|time|times|to|together|too"
    "|tricky|try|turned|two|unlike|until|very|was|wasn't|way|well|were|what|when|where|whereas"
    "|which|while|whole|why|with|within|without|yes|yet|you|your|yours|you're|you'd|wanted"
    "|good|bad|week|month|year|today|day|days|last|usual|usually",
    re.IGNORECASE,
)
TIME = {"today": "today", "week": "week", "month": "month", "year": "year"}
AFTER = {"today", "last", "this", "in", "on", "over", "during", "from", "to", "by"}
# The new and the old words of one question. A saved card keeps the old ones.
BEST = re.compile("grew the most in percent|made you the most money")
# What the question asks for, and the words for the right stock and for the other one.
COMPARE = {
    "calmest": ({"calmer"}, set()),
    "quietest": ({"quieter", "calmer", "less"}, {"busier", "more"}),
    "busiest": ({"busier", "more"}, {"quieter", "calmer", "less"}),
    "closest": ({"closer", "nearer"}, {"further", "farther"}),
    "furthest": ({"further", "farther"}, {"closer", "nearer"}),
    "surprised": ({"bigger", "larger", "more"}, {"smaller", "less"}),
    "most": ({"more", "bigger", "larger"}, {"less", "smaller"}),
}
COMPARING = {word for sides in COMPARE.values() for side in sides for word in side}
# Kind words about the answer. They say nothing about a price.
KIND = re.compile(
    r"\b(good|nice|great|fair|reasonable|thoughtful) (try|guess|pick|idea|choice|thought)\b",
    re.IGNORECASE,
)
