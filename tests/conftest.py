"""Pytest fixtures: stubbed LLM client + isolated config dir."""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from debate_arena.llm_clients.base import BaseLLMClient, LLMMessage, LLMResponse
from debate_arena.shared import config as config_module


class StubLLMClient(BaseLLMClient):
    """Deterministic LLM stub for tests. Echoes a canned reply, no network."""

    provider_name = "stub"

    def __init__(
        self,
        reply: str = "Stub argument citing [1].",
        model: str = "stub-1",
    ) -> None:
        self._reply = reply
        self._model = model
        self.calls: list[list[LLMMessage]] = []
        # Skip BaseLLMClient.__init__ — we don't need config/gatekeeper for the stub.

    @property
    def model(self) -> str:
        return self._model

    async def complete(  # type: ignore[override]
        self,
        messages: list[LLMMessage],
        *,
        tools: list[dict] | None = None,
    ) -> LLMResponse:
        self.calls.append(list(messages))
        return LLMResponse(
            text=self._reply,
            tokens_in=10,
            tokens_out=20,
            cost_usd=0.0001,
            provider=self.provider_name,
            model=self._model,
            citations=[],
            raw={"stub": True},
        )

    def count_tokens(self, text: str) -> int:
        return max(1, len(text) // 4)


@pytest.fixture
def stub_llm() -> StubLLMClient:
    return StubLLMClient()


@pytest.fixture
def temp_config_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Copy real configs into a temp dir, point env at it, clear caches."""
    src_root = Path(__file__).resolve().parents[1]
    dst = tmp_path / "config"
    shutil.copytree(src_root / "config", dst)
    monkeypatch.setenv("DEBATE_CONFIG_DIR", str(dst))
    monkeypatch.setenv("DEBATE_REPO_ROOT", str(src_root))
    config_module.clear_cache()
    yield dst
    config_module.clear_cache()


@pytest.fixture
def write_config(temp_config_dir: Path):
    """Helper: overwrite a JSON config file in the temp dir."""

    def _write(name: str, payload: dict) -> Path:
        path = temp_config_dir / name
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        config_module.clear_cache()
        return path

    return _write
