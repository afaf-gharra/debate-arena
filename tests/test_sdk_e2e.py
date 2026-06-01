"""End-to-end tests for the DebateSDK run_debate / stream_debate paths."""

from __future__ import annotations

import json
from typing import Any

import pytest

from debate_arena.agents import judge_agent as judge_mod
from debate_arena.sdk.events import SDKEvent
from debate_arena.sdk.sdk import DebateSDK
from debate_arena.shared.protocol import Role
from tests.conftest import StubLLMClient


def _judge_payload() -> str:
    scores = {
        "clarity": 0.7,
        "rebuttal_quality": 0.7,
        "citation_use": 0.7,
        "rhetorical_force": 0.7,
        "internal_consistency": 0.7,
    }
    return json.dumps(
        {
            "scores": {"pro": scores, "con": dict.fromkeys(scores, 0.4)},
            "winner": "pro",
            "rationale": "stub",
        }
    )


def _trim_debate_config(write_config: Any) -> None:
    write_config(
        "debate.json",
        {
            "topic": "Does God exist?",
            "pings_per_side": 1,
            "opening_statement_max_words": 80,
            "ping_max_words": 60,
            "require_citations": True,
            "min_citations_per_ping": 1,
            "judge": {
                "rubric_weights": {
                    "clarity": 0.2,
                    "rebuttal_quality": 0.3,
                    "citation_use": 0.2,
                    "rhetorical_force": 0.15,
                    "internal_consistency": 0.15,
                },
                "tiebreak_order": ["rebuttal_quality", "citation_use", "clarity"],
            },
        },
    )


def test_sdk_run_debate_blocking(temp_config_dir, write_config, monkeypatch) -> None:
    _trim_debate_config(write_config)
    monkeypatch.setenv("DEBATE_STUB_LLM", "1")
    monkeypatch.setattr(
        judge_mod,
        "make_client",
        lambda *_a, **_k: StubLLMClient(reply=_judge_payload()),
    )

    events: list[SDKEvent] = []
    sdk = DebateSDK(on_event=events.append)
    result = sdk.run_debate()

    assert result.verdict is not None
    assert result.verdict.verdict.winner == Role.PRO
    assert any(e.kind == "verdict" for e in events)
    assert any(e.kind == "argument" for e in events)


@pytest.mark.asyncio
async def test_sdk_stream_debate(temp_config_dir, write_config, monkeypatch) -> None:
    _trim_debate_config(write_config)
    monkeypatch.setenv("DEBATE_STUB_LLM", "1")
    monkeypatch.setattr(
        judge_mod,
        "make_client",
        lambda *_a, **_k: StubLLMClient(reply=_judge_payload()),
    )

    sdk = DebateSDK()
    seen: list[str] = []
    async for evt in sdk.stream_debate():
        seen.append(evt.kind)

    assert "argument" in seen
    assert "verdict" in seen
    assert seen[-1] == "verdict"
