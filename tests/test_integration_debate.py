"""End-to-end integration test using stub LLMs in the real subprocess pipeline."""

from __future__ import annotations

import json
import os

import pytest

from debate_arena.agents import judge_agent as judge_mod
from debate_arena.services.debate_orchestrator import DebateOrchestrator
from debate_arena.shared.protocol import Role
from tests.conftest import StubLLMClient

pytestmark = pytest.mark.asyncio


def _scores(v: float) -> dict[str, float]:
    return {
        "clarity": v,
        "rebuttal_quality": v,
        "citation_use": v,
        "rhetorical_force": v,
        "internal_consistency": v,
    }


async def test_full_debate_with_stubs(temp_config_dir, write_config, monkeypatch) -> None:
    # Trim the debate so the test is fast.
    debate = {
        "topic": "Does God exist?",
        "pings_per_side": 2,
        "opening_statement_max_words": 100,
        "ping_max_words": 80,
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
    }
    write_config("debate.json", debate)

    # Make the children use stubs.
    monkeypatch.setenv("DEBATE_STUB_LLM", "1")

    # Stub the in-process Judge LLM too.
    judge_payload = json.dumps(
        {
            "scores": {"pro": _scores(0.7), "con": _scores(0.4)},
            "winner": "pro",
            "rationale": "Stub judgment.",
        }
    )
    monkeypatch.setattr(
        judge_mod, "make_client", lambda *_a, **_k: StubLLMClient(reply=judge_payload)
    )

    events: list[dict] = []
    orch = DebateOrchestrator(on_event=events.append)
    result = await orch.run()

    assert result.verdict is not None
    assert result.verdict.verdict.winner == Role.PRO
    assert len(result.transcript) == 2 * debate["pings_per_side"]
    assert result.transcript_path.is_file()
    # Transcript file contains a header, all messages, and a verdict line.
    lines = result.transcript_path.read_text(encoding="utf-8").strip().splitlines()
    kinds = [json.loads(line)["kind"] for line in lines]
    assert kinds[0] == "header"
    assert kinds[-1] == "verdict"
    assert kinds.count("message") == 2 * debate["pings_per_side"]

    # Events emitted for every argument + verdict.
    arg_events = [e for e in events if e["kind"] == "argument"]
    assert len(arg_events) == 2 * debate["pings_per_side"]
    assert any(e["kind"] == "verdict" for e in events)

    # Cleanup the stub env var so it doesn't leak.
    os.environ.pop("DEBATE_STUB_LLM", None)
