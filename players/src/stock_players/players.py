"""The three AI players. The prices are dollars for a million tokens, from December 23, 2026."""

from decimal import Decimal
from typing import NamedTuple


class Player(NamedTuple):
    name: str
    model: str
    dated_model: str
    provider: str
    provider_name: str
    price_in: Decimal
    price_out: Decimal

    def is_from(self, body: dict) -> bool:
        """The answer really comes from this model, directly from its maker.

        A refusal that comes as an error may have no names. We only allow one maker.
        """
        if body.get("refused"):
            return body.get("provider") in (None, self.provider_name)
        models = (self.model, self.dated_model)
        return body.get("model") in models and body.get("provider") == self.provider_name


PLAYERS = (
    Player(
        *("ChatGPT", "openai/gpt-6.2-sol", "openai/gpt-6.2-sol-20261117", "openai", "OpenAI"),
        *(Decimal(2), Decimal(10)),
    ),
    Player(
        *("Claude", "anthropic/claude-sonnet-5.6", "anthropic/claude-sonnet-5.6-20261221"),
        *("anthropic", "Anthropic", Decimal(2), Decimal(10)),
    ),
    Player(
        *("Grok", "x-ai/grok-4.7", "x-ai/grok-4.7-20260916", "xai", "xAI"),
        *(Decimal(2), Decimal(6)),
    ),
)
