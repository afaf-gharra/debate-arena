"""Direct tests for the Tavily and DuckDuckGo search backend functions."""

from __future__ import annotations

import sys
import types
from typing import Any

import pytest

from debate_arena.tools import web_search as ws

pytestmark = pytest.mark.asyncio


async def test_tavily_search_requires_api_key(monkeypatch) -> None:
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="TAVILY_API_KEY"):
        await ws._tavily_search("q", 3)


async def test_tavily_search_maps_results(monkeypatch) -> None:
    monkeypatch.setenv("TAVILY_API_KEY", "fake")

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.api_key = api_key

        async def search(self, query: str, max_results: int) -> dict[str, Any]:
            return {
                "results": [
                    {"url": "https://a", "title": "A" * 250, "content": "x" * 500},
                    {"url": "https://b", "title": "B", "content": "short"},
                ]
            }

    fake_module = types.ModuleType("tavily")
    fake_module.AsyncTavilyClient = FakeClient  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "tavily", fake_module)

    out = await ws._tavily_search("hello", max_results=2)
    assert len(out) == 2
    assert out[0].url == "https://a"
    assert len(out[0].title) <= 200
    assert len(out[0].snippet) <= 400
    assert out[1].title == "B"


async def test_ddg_search_maps_results(monkeypatch) -> None:
    class FakeDDGS:
        def __enter__(self) -> FakeDDGS:
            return self

        def __exit__(self, *_: Any) -> None:
            return None

        def text(self, query: str, max_results: int) -> list[dict[str, str]]:
            return [
                {"href": "https://h", "title": "H", "body": "body text"},
                {"href": "https://i", "title": None, "body": None},  # type: ignore[dict-item]
            ]

    fake_module = types.ModuleType("duckduckgo_search")
    fake_module.DDGS = FakeDDGS  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "duckduckgo_search", fake_module)

    out = await ws._ddg_search("q", 2)
    assert out[0].url == "https://h"
    assert out[0].title == "H"
    assert out[1].title == ""
    assert out[1].snippet == ""
