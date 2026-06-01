"""The DebateSDK facade. UIs depend on THIS module only."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

from debate_arena.sdk.events import SDKEvent
from debate_arena.services.debate_orchestrator import (
    DebateOrchestrator,
    DebateResult,
    stream_events,
)
from debate_arena.shared.config import (
    DebateConfig,
    SetupConfig,
    load_debate,
    load_setup,
)
from debate_arena.shared.version import __version__


class DebateSDK:
    """Run debates and stream events. The only public entry point."""

    def __init__(self, on_event: Callable[[SDKEvent], None] | None = None) -> None:
        self._on_event = on_event

    # ----- introspection --------------------------------------------------

    @property
    def version(self) -> str:
        return __version__

    @staticmethod
    def setup() -> SetupConfig:
        return load_setup()

    @staticmethod
    def debate_config() -> DebateConfig:
        return load_debate()

    # ----- blocking run ---------------------------------------------------

    def run_debate(self) -> DebateResult:
        """Run a debate end-to-end and return the final result. Blocks."""
        return asyncio.run(self._run_async())

    async def _run_async(self) -> DebateResult:
        callback = None
        if self._on_event:
            on_evt = self._on_event

            def cb(raw: dict[str, Any]) -> None:
                on_evt(SDKEvent.model_validate(raw))

            callback = cb
        orchestrator = DebateOrchestrator(on_event=callback)
        return await orchestrator.run()

    # ----- streaming ------------------------------------------------------

    async def stream_debate(self) -> AsyncIterator[SDKEvent]:
        """Yield typed events as the debate progresses."""
        orchestrator = DebateOrchestrator()
        async for raw in stream_events(orchestrator):
            yield SDKEvent.model_validate(raw)
