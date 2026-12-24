"""The four AI players. The prices are dollars for a million tokens, from December 24, 2026.

DeepSeek is an open model that many companies run. We use one company, Fireworks. It has no
thinking level "medium", so it uses "high", its normal one.
"""

from decimal import Decimal
from typing import NamedTuple


class Player(NamedTuple):
    name: str
    model: str
    dated_model: str
    provider: str
    provider_name: str
    effort: str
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
        *(
            "ChatGPT",
            "openai/gpt-6.2-sol",
            "openai/gpt-6.2-sol-20261117",
            "openai",
            "OpenAI",
            "medium",
        ),
        *(Decimal(2), Decimal(10)),
    ),
    Player(
        *("Claude", "anthropic/claude-sonnet-5.6", "anthropic/claude-sonnet-5.6-20261221"),
        *("anthropic", "Anthropic", "medium", Decimal(2), Decimal(10)),
    ),
    Player(
        *("Grok", "x-ai/grok-4.7", "x-ai/grok-4.7-20260916", "xai", "xAI", "medium"),
        *(Decimal(2), Decimal(6)),
    ),
    Player(
        *("DeepSeek", "deepseek/deepseek-v4.1-flash-1214", "deepseek/deepseek-v4.1-flash-20261214"),
        *("fireworks", "Fireworks", "high", Decimal("0.15"), Decimal("0.6")),
    ),
)
