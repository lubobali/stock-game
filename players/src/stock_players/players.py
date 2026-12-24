"""The three AI players. The prices are dollars for a million tokens, from December 23, 2026."""

from typing import NamedTuple


class Player(NamedTuple):
    name: str
    model: str
    provider: str
    price_in: float
    price_out: float


PLAYERS = (
    Player("ChatGPT", "openai/gpt-6.2-sol", "openai", 2.0, 10.0),
    Player("Claude", "anthropic/claude-sonnet-5.6", "anthropic", 2.0, 10.0),
    Player("Grok", "x-ai/grok-4.7", "xai", 2.0, 6.0),
)
