from __future__ import annotations

import pytest

from debate_arena.shared.protocol import (
    Citation,
    Message,
    MessageType,
    Metadata,
    Role,
    RubricScores,
    Verdict,
)


def test_message_round_trip() -> None:
    msg = Message(
        **{"from": "father", "to": "pro"},
        type=MessageType.SYSTEM,
        round=1,
        content="hello",
        citations=[Citation(url="https://x.test", title="t")],
    )
    line = msg.to_json_line()
    assert '"from"' in line and '"to"' in line
    rt = Message.from_json_line(line)
    assert rt.sender == "father"
    assert rt.recipient == "pro"
    assert rt.citations[0].url == "https://x.test"


def test_message_extra_field_forbidden() -> None:
    with pytest.raises(Exception):
        Message.model_validate(
            {"from": "father", "to": "pro", "type": "system", "bogus": 1}
        )


def test_metadata_allows_extra() -> None:
    m = Metadata(tokens_in=1, tokens_out=2, cost_usd=0.01, provider="x", model="y", extra=1)
    assert m.model_dump()["extra"] == 1


def test_verdict_from_raw_rejects_tie() -> None:
    payload = {
        "scores": {
            "pro": _full_scores(0.5),
            "con": _full_scores(0.5),
        },
        "winner": "tie",
        "rationale": "x",
    }
    with pytest.raises(ValueError):
        Verdict.from_raw(payload)


def test_verdict_from_raw_valid() -> None:
    payload = {
        "scores": {"pro": _full_scores(0.6), "con": _full_scores(0.4)},
        "winner": "PRO",
        "rationale": "ok",
    }
    v = Verdict.from_raw(payload)
    assert v.winner == Role.PRO


def test_rubric_scores_in_range() -> None:
    with pytest.raises(Exception):
        RubricScores(
            clarity=1.5,
            rebuttal_quality=0.5,
            citation_use=0.5,
            rhetorical_force=0.5,
            internal_consistency=0.5,
        )


def _full_scores(v: float) -> dict[str, float]:
    return {
        "clarity": v,
        "rebuttal_quality": v,
        "citation_use": v,
        "rhetorical_force": v,
        "internal_consistency": v,
    }
