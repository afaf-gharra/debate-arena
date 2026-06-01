"""Watchdog supervisor with keep-alive pings and bounded auto-restart.

Used by ``DebateOrchestrator`` to supervise the Pro/Con child processes. The watchdog does NOT
spawn processes itself — the orchestrator hands it a re-spawn callback so process management
stays in one place.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from debate_arena.shared.logger import get_logger, log_event


@dataclass
class ChildState:
    name: str
    respawn: Callable[[], Awaitable[None]]
    last_keepalive: float = field(default_factory=time.monotonic)
    restarts: int = 0


class WatchdogError(RuntimeError):
    """Raised when a child has been restarted ``max_restarts`` times and still misses keep-alives."""


class Watchdog:
    """Run as an asyncio task alongside the orchestrator."""

    def __init__(
        self,
        keepalive_interval_seconds: float,
        missed_keepalives_before_restart: int,
        max_restarts_per_child: int,
        logger: logging.Logger | None = None,
    ) -> None:
        self.interval = keepalive_interval_seconds
        self.missed_threshold = missed_keepalives_before_restart
        self.max_restarts = max_restarts_per_child
        self.children: dict[str, ChildState] = {}
        self.logger = logger or get_logger("debate_arena.watchdog")
        self._stop = asyncio.Event()

    def register(self, name: str, respawn: Callable[[], Awaitable[None]]) -> None:
        self.children[name] = ChildState(name=name, respawn=respawn)

    def heartbeat(self, name: str) -> None:
        if name in self.children:
            self.children[name].last_keepalive = time.monotonic()

    def stop(self) -> None:
        self._stop.set()

    async def run(self) -> None:
        """Loop until ``stop()``; restart any child whose last keep-alive is too old."""
        threshold = self.interval * self.missed_threshold
        while not self._stop.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop.wait(), timeout=self.interval)
            now = time.monotonic()
            for child in list(self.children.values()):
                if now - child.last_keepalive <= threshold:
                    continue
                if child.restarts >= self.max_restarts:
                    log_event(
                        self.logger,
                        logging.ERROR,
                        "Child exceeded max restarts",
                        child=child.name,
                        restarts=child.restarts,
                    )
                    raise WatchdogError(
                        f"Child {child.name!r} exceeded max restarts ({self.max_restarts})."
                    )
                child.restarts += 1
                log_event(
                    self.logger,
                    logging.WARNING,
                    "Restarting child",
                    child=child.name,
                    restart_number=child.restarts,
                )
                try:
                    await child.respawn()
                    child.last_keepalive = time.monotonic()
                except Exception as exc:
                    log_event(
                        self.logger,
                        logging.ERROR,
                        "Respawn failed",
                        child=child.name,
                        error=repr(exc),
                    )
                    raise
