from __future__ import annotations

from collections.abc import Iterator

import pytest

from debate_arena.agents import base_agent as base_agent_mod
from debate_arena.agents.con_agent import ConAgent
from debate_arena.agents.pro_agent import ProAgent
from debate_arena.shared.protocol import Citation, Message, MessageType
from debate_arena.tools import web_search as ws_mod
from tests.conftest import StubLLMClient

pytestmark = pytest.mark.asyncio


@pytest.fixture
def stubbed_agents(temp_config_dir, monkeypatch) -> Iterator[StubLLMClient]:
    """Patch ``make_client`` and the web-search tool so agents use stubs."""
    stub = StubLLMClient(reply="My stubbed argument citing [1].")
    monkeypatch.setattr(base_agent_mod, "make_client", lambda *_a, **_k: stub)

    async def fake_search(self, query: str):
        return [Citation(url="https://stub.example", title="Stub source", snippet="snip")]

    monkeypatch.setattr(ws_mod.WebSearchTool, "search", fake_search)
    yield stub


async def test_pro_agent_responds_to_opening(stubbed_agents) -> None:
    agent = ProAgent()
    incoming = Message(
        **{"from": "father", "to": "pro"},
        type=MessageType.SYSTEM,
        round=1,
        content="open",
    )
    reply = await agent.respond(incoming)
    assert reply.sender == "pro"
    assert reply.recipient == "father"
    assert reply.type == MessageType.ARGUMENT.value
    assert reply.round == 1
    assert reply.citations  # at least one
    assert "stubbed" in reply.content.lower()


async def test_con_agent_responds_to_counter(stubbed_agents) -> None:
    agent = ConAgent()
    incoming = Message(
        **{"from": "father", "to": "con"},
        type=MessageType.COUNTER,
        round=2,
        content="Pro just said XYZ",
    )
    reply = await agent.respond(incoming)
    assert reply.sender == "con"
    assert reply.type == MessageType.ARGUMENT.value
    assert reply.round == 2


async def test_handle_keepalive_replies_alive(stubbed_agents) -> None:
    agent = ProAgent()
    incoming = Message(
        **{"from": "father", "to": "pro"}, type=MessageType.KEEPALIVE, round=0
    )
    reply = await agent.handle(incoming)
    assert reply is not None
    assert reply.type == MessageType.KEEPALIVE.value


async def test_handle_unknown_returns_none(stubbed_agents) -> None:
    agent = ProAgent()
    msg = Message(
        **{"from": "father", "to": "pro"}, type=MessageType.VERDICT, round=0
    )
    assert await agent.handle(msg) is None


async def test_persona_loaded_in_system_prompt(stubbed_agents) -> None:
    agent = ProAgent()
    sp = agent.system_prompt()
    assert "DEBATE TOPIC" in sp
    # Persona file content should be present
    assert len(sp) > 100
