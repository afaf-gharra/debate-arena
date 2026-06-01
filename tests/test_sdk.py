from __future__ import annotations

import pytest

from debate_arena.sdk.events import SDKEvent
from debate_arena.sdk.sdk import DebateSDK


def test_sdk_exposes_version_and_config(temp_config_dir) -> None:
    sdk = DebateSDK()
    assert sdk.version == "1.00"
    assert sdk.setup().agents["pro"].provider == "openai"
    assert sdk.debate_config().pings_per_side > 0


def test_sdk_event_validates() -> None:
    e = SDKEvent.model_validate({"kind": "argument", "ts": "2024-01-01T00:00:00Z", "data": {}})
    assert e.kind == "argument"
    with pytest.raises(Exception):
        SDKEvent.model_validate({"kind": "bogus", "ts": "x", "data": {}})
