"""Wire-protocol Pydantic models — the single source of truth for messages between processes."""

from __future__ import annotations

import json
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class Role(str, Enum):
    FATHER = "father"
    PRO = "pro"
    CON = "con"
    JUDGE = "judge"


class MessageType(str, Enum):
    SYSTEM = "system"
    ARGUMENT = "argument"
    COUNTER = "counter"
    VERDICT = "verdict"
    KEEPALIVE = "keepalive"
    ERROR = "error"


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    title: str
    snippet: str = ""


class Metadata(BaseModel):
    model_config = ConfigDict(extra="allow")
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    provider: str | None = None
    model: str | None = None


class Message(BaseModel):
    """A single JSON-line message sent over stdin/stdout between processes."""

    model_config = ConfigDict(
        use_enum_values=True, extra="forbid", populate_by_name=True
    )

    msg_id: str = Field(default_factory=lambda: str(uuid4()))
    sender: Role = Field(alias="from")
    recipient: Role = Field(alias="to")
    type: MessageType
    round: int = 0
    content: str = ""
    citations: list[Citation] = Field(default_factory=list)
    metadata: Metadata = Field(default_factory=Metadata)

    # JSON serialisation that round-trips through the alias `from`/`to`
    def to_json_line(self) -> str:
        return json.dumps(self.model_dump(by_alias=True), ensure_ascii=False)

    @classmethod
    def from_json_line(cls, line: str) -> Message:
        return cls.model_validate(json.loads(line))


class RubricScores(BaseModel):
    model_config = ConfigDict(extra="allow")
    clarity: float = Field(ge=0.0, le=1.0)
    rebuttal_quality: float = Field(ge=0.0, le=1.0)
    citation_use: float = Field(ge=0.0, le=1.0)
    rhetorical_force: float = Field(ge=0.0, le=1.0)
    internal_consistency: float = Field(ge=0.0, le=1.0)

    def as_dict(self) -> dict[str, float]:
        return self.model_dump()


class Verdict(BaseModel):
    """Structured Judge output. Never a tie."""

    model_config = ConfigDict(extra="forbid")
    scores: dict[str, RubricScores]
    winner: Role
    rationale: str

    @classmethod
    def from_raw(cls, raw: str | dict[str, Any]) -> Verdict:
        data = json.loads(raw) if isinstance(raw, str) else raw
        winner = str(data.get("winner", "")).lower().strip()
        if winner not in {"pro", "con"}:
            raise ValueError(f"Verdict winner must be 'pro' or 'con', got {winner!r}.")
        data["winner"] = winner
        return cls.model_validate(data)
