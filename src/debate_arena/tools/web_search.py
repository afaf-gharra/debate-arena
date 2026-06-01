"""Web search tool.

Primary backend: Tavily (1k free searches/month, structured results).
Fallback: DuckDuckGo (no key required).

All calls go through the ``APIGatekeeper`` so we get retries, timeouts, and rate-limiting
for free. Returns a list of ``Citation`` objects ready to attach to a debate message.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable, Callable

from debate_arena.shared.config import WebSearchConfig, load_setup
from debate_arena.shared.gatekeeper import APIGatekeeper
from debate_arena.shared.protocol import Citation


async def _tavily_search(query: str, max_results: int) -> list[Citation]:
    api_key = os.environ.get("TAVILY_API_KEY")
    if not api_key:
        raise RuntimeError("TAVILY_API_KEY not set.")
    from tavily import AsyncTavilyClient

    client = AsyncTavilyClient(api_key=api_key)
    response = await client.search(query=query, max_results=max_results)
    out: list[Citation] = []
    for r in response.get("results", [])[:max_results]:
        out.append(
            Citation(
                url=r.get("url", ""),
                title=r.get("title", "")[:200],
                snippet=(r.get("content") or "")[:400],
            )
        )
    return out


async def _ddg_search(query: str, max_results: int) -> list[Citation]:
    # ddgs is a sync library; run in a worker thread.
    from duckduckgo_search import DDGS

    def _run() -> list[Citation]:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
        return [
            Citation(
                url=r.get("href", ""),
                title=(r.get("title") or "")[:200],
                snippet=(r.get("body") or "")[:400],
            )
            for r in results
        ]

    return await asyncio.to_thread(_run)


SEARCH_BACKENDS: dict[str, Callable[[str, int], Awaitable[list[Citation]]]] = {
    "tavily": _tavily_search,
    "duckduckgo": _ddg_search,
}


class WebSearchTool:
    """Single point of entry for web search."""

    def __init__(
        self,
        gatekeeper: APIGatekeeper,
        config: WebSearchConfig | None = None,
    ) -> None:
        self.gatekeeper = gatekeeper
        self.config = config or load_setup().web_search

    async def search(self, query: str) -> list[Citation]:
        backends = [self.config.primary, self.config.fallback]
        last_exc: BaseException | None = None
        for backend in backends:
            if backend not in SEARCH_BACKENDS:
                continue
            func = SEARCH_BACKENDS[backend]
            try:
                # Each backend has its own rate-limit bucket in rate_limits.json.
                result, _ = await self.gatekeeper.call(
                    backend,
                    lambda func=func: func(query, self.config.max_results),
                    timeout_seconds=self.config.timeout_seconds,
                )
                if result:
                    return result
            except Exception as exc:
                last_exc = exc
                continue
        if last_exc is not None:
            # Final fallback: return empty rather than crashing the debate.
            return []
        return []


# OpenAI/Anthropic tool descriptors so we can register the tool with each provider.
OPENAI_TOOL_SCHEMA: dict = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": "Search the web for evidence to support an argument. Returns titles, URLs, and snippets.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query."},
            },
            "required": ["query"],
        },
    },
}

ANTHROPIC_TOOL_SCHEMA: dict = {
    "name": "web_search",
    "description": "Search the web for evidence to support an argument. Returns titles, URLs, and snippets.",
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query."},
        },
        "required": ["query"],
    },
}
