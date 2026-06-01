from __future__ import annotations

import json

import pytest

from debate_arena.agents import judge_agent as judge_mod
from debate_arena.agents.judge_agent import JudgeAgent, _apply_tiebreak, _extract_json
from debate_arena.shared.gatekeeper import APIGatekeeper
from debate_arena.shared.protocol import Message, MessageType, Role, RubricScores, Verdict
from tests.conftest import StubLLMClient


def _scores(v: float) -> dict[str, float]:
    return {
        "clarity": v,
        "rebuttal_quality": v,
        "citation_use": v,
        "rhetorical_force": v,
        "internal_consistency": v,
    }


def test_extract_json_handles_extra_prose() -> None:
    text = "Here is my answer:\n```json\n{\"a\": 1}\n```\nThanks"
    assert _extract_json(text) == {"a": 1}


def test_extract_json_raises_when_missing() -> None:
    with pytest.raises(ValueError):
        _extract_json("no json here at all")


def test_apply_tiebreak_winner_by_total() -> None:
    verdict = Verdict(
        scores={
            "pro": RubricScores(**_scores(0.8)),
            "con": RubricScores(**_scores(0.4)),
        },
        winner=Role.PRO,
        rationale="x",
    )
    out = _apply_tiebreak(verdict, {"pro": 0.8, "con": 0.4}, ["clarity"])
    assert out.winner == Role.PRO


def test_apply_tiebreak_resolves_exact_tie_via_order() -> None:
    pro_scores = _scores(0.5)
    con_scores = _scores(0.5)
    pro_scores["rebuttal_quality"] = 0.9
    con_scores["rebuttal_quality"] = 0.4
    verdict = Verdict(
        scores={
            "pro": RubricScores(**pro_scores),
            "con": RubricScores(**con_scores),
        },
        winner=Role.CON,
        rationale="x",
    )
    out = _apply_tiebreak(
        verdict, {"pro": 0.5, "con": 0.5}, ["rebuttal_quality", "citation_use"]
    )
    assert out.winner == Role.PRO


async def test_judge_runs_end_to_end(temp_config_dir, monkeypatch) -> None:
    payload = json.dumps(
        {
            "scores": {"pro": _scores(0.7), "con": _scores(0.5)},
            "winner": "pro",
            "rationale": "Pro's evidence was stronger.",
        }
    )
    stub = StubLLMClient(reply=payload)
    monkeypatch.setattr(judge_mod, "make_client", lambda *_a, **_k: stub)

    history = [
        Message(
            **{"from": "pro", "to": "father"},
            type=MessageType.ARGUMENT,
            round=1,
            content="Pro arg",
        ),
        Message(
            **{"from": "con", "to": "father"},
            type=MessageType.ARGUMENT,
            round=1,
            content="Con arg",
        ),
    ]
    judge = JudgeAgent(APIGatekeeper())
    result = await judge.judge(history)
    assert result.verdict.winner == Role.PRO
    assert result.weighted_totals["pro"] > result.weighted_totals["con"]
