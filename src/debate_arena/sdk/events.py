"""Typed SDK events. Wraps the orchestrator's raw dict-events with a thin Pydantic layer."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


class SDKEvent(BaseModel):
    kind: Literal["argument", "phase", "verdict"]
    ts: str
    data: dict[str, Any]
