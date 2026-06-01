from __future__ import annotations

from collections.abc import Awaitable, Callable

import pytest

from debate_arena.shared.gatekeeper import APIGatekeeper
from debate_arena.shared.protocol import Citation
from debate_arena.tools import web_search as ws

pytestmark = pytest.mark.asyncio


def _stub_backend(
    results: list[Citation] | None = None,
    raises: Exception | None = None,
) -> Callable[[str, int], Awaitable[list[Citation]]]:
    async def _impl(query: str, max_results: int) -> list[Citation]:
        if raises is not None:
            raise raises
        return list(results or [])

    return _impl


async def test_primary_returns_results(temp_config_dir, monkeypatch) -> None:
    citation = Citation(url="https://x", title="T", snippet="S")
    monkeypatch.setitem(ws.SEARCH_BACKENDS, "tavily", _stub_backend([citation]))
    monkeypatch.setitem(ws.SEARCH_BACKENDS, "duckduckgo", _stub_backend(raises=AssertionError()))
    tool = ws.WebSearchTool(APIGatekeeper())
    out = await tool.search("hello")
    assert out == [citation]


async def test_falls_back_to_secondary(temp_config_dir, monkeypatch) -> None:
    cite = Citation(url="https://y", title="Y", snippet="")
    monkeypatch.setitem(ws.SEARCH_BACKENDS, "tavily", _stub_backend(raises=RuntimeError("boom")))
    monkeypatch.setitem(ws.SEARCH_BACKENDS, "duckduckgo", _stub_backend([cite]))
    tool = ws.WebSearchTool(APIGatekeeper())
    out = await tool.search("hello")
    assert out == [cite]


async def test_returns_empty_when_all_fail(temp_config_dir, monkeypatch) -> None:
    monkeypatch.setitem(ws.SEARCH_BACKENDS, "tavily", _stub_backend(raises=RuntimeError()))
    monkeypatch.setitem(ws.SEARCH_BACKENDS, "duckduckgo", _stub_backend(raises=RuntimeError()))
    tool = ws.WebSearchTool(APIGatekeeper())
    assert await tool.search("hi") == []
