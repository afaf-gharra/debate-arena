"""Tests for ClaudeClient, OpenAIClient, and the factory."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from debate_arena.llm_clients import factory as factory_mod
from debate_arena.llm_clients.base import LLMMessage
from debate_arena.llm_clients.claude_client import ClaudeClient
from debate_arena.llm_clients.openai_client import OpenAIClient
from debate_arena.shared.gatekeeper import APIGatekeeper

# ---------------------------------------------------------------------------
# factory
# ---------------------------------------------------------------------------


def test_factory_unknown_provider_raises(temp_config_dir) -> None:
    with pytest.raises(ValueError, match="Unknown provider"):
        factory_mod.make_client("not-a-provider", APIGatekeeper())


def test_factory_provider_not_in_setup(temp_config_dir, monkeypatch) -> None:
    real = factory_mod.load_setup()
    trimmed = real.model_copy(
        update={"providers": {k: v for k, v in real.providers.items() if k != "openai"}}
    )
    monkeypatch.setattr(factory_mod, "load_setup", lambda: trimmed)
    with pytest.raises(ValueError, match="not configured"):
        factory_mod.make_client("openai", APIGatekeeper())


def test_factory_makes_claude_client(temp_config_dir, monkeypatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    client = factory_mod.make_client("claude", APIGatekeeper())
    assert isinstance(client, ClaudeClient)
    assert client.provider_name == "claude"


def test_factory_makes_openai_client(temp_config_dir, monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    client = factory_mod.make_client("openai", APIGatekeeper())
    assert isinstance(client, OpenAIClient)
    assert client.provider_name == "openai"


# ---------------------------------------------------------------------------
# ClaudeClient
# ---------------------------------------------------------------------------


def test_claude_requires_api_key(temp_config_dir, monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    setup = factory_mod.load_setup()
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        ClaudeClient(setup.providers["claude"], APIGatekeeper())


def test_claude_count_tokens(temp_config_dir, monkeypatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    setup = factory_mod.load_setup()
    c = ClaudeClient(setup.providers["claude"], APIGatekeeper())
    assert c.count_tokens("") == 1
    assert c.count_tokens("a" * 40) == 10


def test_claude_split_system() -> None:
    sys_text, chat = ClaudeClient._split_system(
        [
            LLMMessage(role="system", content="rules"),
            LLMMessage(role="system", content="more rules"),
            LLMMessage(role="user", content="hi"),
            LLMMessage(role="assistant", content="hello"),
        ]
    )
    assert sys_text == "rules\n\nmore rules"
    assert chat == [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
    ]


@pytest.mark.asyncio
async def test_claude_complete_happy_path(temp_config_dir, monkeypatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    setup = factory_mod.load_setup()
    client = ClaudeClient(setup.providers["claude"], APIGatekeeper())

    fake_block = SimpleNamespace(type="text", text="hello world")
    fake_response = SimpleNamespace(
        content=[fake_block],
        usage=SimpleNamespace(input_tokens=12, output_tokens=4),
    )

    async def fake_create(**_: Any) -> Any:
        return fake_response

    client._client = SimpleNamespace(
        messages=SimpleNamespace(create=fake_create)
    )

    resp = await client.complete(
        [
            LLMMessage(role="system", content="be brief"),
            LLMMessage(role="user", content="hi"),
        ]
    )
    assert resp.text == "hello world"
    assert resp.tokens_in == 12
    assert resp.tokens_out == 4
    assert resp.provider == "claude"
    assert resp.cost_usd >= 0


# ---------------------------------------------------------------------------
# OpenAIClient
# ---------------------------------------------------------------------------


def test_openai_requires_api_key(temp_config_dir, monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    setup = factory_mod.load_setup()
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        OpenAIClient(setup.providers["openai"], APIGatekeeper())


def test_openai_count_tokens(temp_config_dir, monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    setup = factory_mod.load_setup()
    c = OpenAIClient(setup.providers["openai"], APIGatekeeper())
    assert c.count_tokens("") == 0
    assert c.count_tokens("hello world") > 0


@pytest.mark.asyncio
async def test_openai_complete_happy_path(temp_config_dir, monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    setup = factory_mod.load_setup()
    client = OpenAIClient(setup.providers["openai"], APIGatekeeper())

    fake_msg = SimpleNamespace(content="  the answer  ")
    fake_choice = SimpleNamespace(message=fake_msg)
    fake_usage = SimpleNamespace(prompt_tokens=7, completion_tokens=3)
    fake_response = SimpleNamespace(choices=[fake_choice], usage=fake_usage)

    async def fake_create(**_: Any) -> Any:
        return fake_response

    client._client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create))
    )

    resp = await client.complete([LLMMessage(role="user", content="hi")])
    assert resp.text == "the answer"
    assert resp.tokens_in == 7
    assert resp.tokens_out == 3
    assert resp.provider == "openai"
