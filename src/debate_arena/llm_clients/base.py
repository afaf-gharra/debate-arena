"""Abstract LLM client base.

Concrete providers (Claude, OpenAI) subclass this. The base owns:
- gatekeeper-mediated request execution
- token accounting plumbing (subclass returns the counts)
- a uniform ``complete`` interface that returns an ``LLMResponse``
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from debate_arena.shared.config import ProviderConfig
from debate_arena.shared.gatekeeper import APIGatekeeper
from debate_arena.shared.protocol import Citation


@dataclass
class LLMResponse:
    text: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    provider: str
    model: str
    citations: list[Citation] = field(default_factory=list)
    raw: Any = None


@dataclass
class LLMMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


class BaseLLMClient(ABC):
    """Abstract LLM provider client. One instance per agent process."""

    provider_name: str = "base"

    def __init__(
        self,
        config: ProviderConfig,
        gatekeeper: APIGatekeeper,
    ) -> None:
        self.config = config
        self.gatekeeper = gatekeeper

    @abstractmethod
    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        """Run a single completion."""

    @abstractmethod
    def count_tokens(self, text: str) -> int:
        """Rough token estimate for budget pre-checks."""

    def estimate_messages_tokens(self, messages: list[LLMMessage]) -> int:
        return sum(self.count_tokens(m.content) for m in messages)
