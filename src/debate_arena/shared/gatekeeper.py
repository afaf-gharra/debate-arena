"""API Gatekeeper: centralised rate-limiting, retries, timeouts, and budget tracking.

Every outbound LLM/search call MUST go through ``APIGatekeeper.call``. This is the only place
in the system that knows about provider quotas, exponential backoff, and the monthly budget.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TypeVar

from debate_arena.shared.config import ProviderLimits, RateLimitsConfig, load_rate_limits
from debate_arena.shared.logger import get_logger, log_event

T = TypeVar("T")


class RateLimitedError(RuntimeError):
    """Raised when the per-minute budget is exhausted and retries are spent."""


class BudgetExceededError(RuntimeError):
    """Raised when the monthly USD budget is exceeded."""


class APITimeoutError(RuntimeError):
    """Raised when a single call exceeds its timeout."""


@dataclass
class ProviderState:
    limits: ProviderLimits
    request_times: deque[float] = field(default_factory=deque)
    token_counts: deque[tuple[float, int]] = field(default_factory=deque)


class APIGatekeeper:
    """Per-process gatekeeper. Thread-safe via asyncio.Lock for the budget tally."""

    def __init__(
        self,
        rate_limits: RateLimitsConfig | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.config = rate_limits or load_rate_limits()
        self._providers: dict[str, ProviderState] = {
            name: ProviderState(limits=limits)
            for name, limits in self.config.providers.items()
        }
        self._spent_usd = 0.0
        self._lock = asyncio.Lock()
        self.logger = logger or get_logger("debate_arena.gatekeeper")

    # ----- accounting ----------------------------------------------------

    @property
    def spent_usd(self) -> float:
        return self._spent_usd

    def _check_budget(self) -> None:
        if self._spent_usd >= self.config.monthly_budget_usd:
            raise BudgetExceededError(
                f"Monthly budget ${self.config.monthly_budget_usd:.2f} reached "
                f"(spent ${self._spent_usd:.4f})."
            )

    def _prune(self, now: float, state: ProviderState) -> None:
        window = 60.0
        while state.request_times and now - state.request_times[0] > window:
            state.request_times.popleft()
        while state.token_counts and now - state.token_counts[0][0] > window:
            state.token_counts.popleft()

    def _can_proceed(self, state: ProviderState, tokens_estimate: int) -> tuple[bool, float]:
        """Return ``(ok, wait_seconds)``. ``wait_seconds`` is 0 when ok."""
        now = time.monotonic()
        self._prune(now, state)
        if len(state.request_times) >= state.limits.requests_per_minute:
            wait = 60.0 - (now - state.request_times[0]) + 0.01
            return False, max(wait, 0.05)
        if state.limits.tokens_per_minute is not None:
            used = sum(c for _, c in state.token_counts)
            if used + tokens_estimate > state.limits.tokens_per_minute:
                wait = 60.0 - (now - state.token_counts[0][0]) + 0.01 if state.token_counts else 1.0
                return False, max(wait, 0.05)
        return True, 0.0

    def _record_usage(
        self,
        provider: str,
        tokens_in: int,
        tokens_out: int,
    ) -> float:
        state = self._providers[provider]
        state.request_times.append(time.monotonic())
        if state.limits.tokens_per_minute is not None:
            state.token_counts.append((time.monotonic(), tokens_in + tokens_out))
        cost = 0.0
        if state.limits.input_price_per_1k_tokens_usd is not None:
            cost += (tokens_in / 1000) * state.limits.input_price_per_1k_tokens_usd
        if state.limits.output_price_per_1k_tokens_usd is not None:
            cost += (tokens_out / 1000) * state.limits.output_price_per_1k_tokens_usd
        self._spent_usd += cost
        return cost

    # ----- main entry ----------------------------------------------------

    async def call(
        self,
        provider: str,
        func: Callable[[], Awaitable[T]],
        *,
        timeout_seconds: float,
        tokens_estimate: int = 0,
        tokens_used: Callable[[T], tuple[int, int]] | None = None,
    ) -> tuple[T, float]:
        """Invoke ``func`` under provider limits, returning ``(result, cost_usd)``.

        - Throttles when over RPM/TPM.
        - Retries with exponential backoff on transient exceptions.
        - Enforces ``timeout_seconds`` per attempt.
        - Records usage & cost via ``tokens_used(result)``; raises on budget overrun.
        """
        if provider not in self._providers:
            raise ValueError(f"Unknown provider {provider!r}.")
        state = self._providers[provider]
        async with self._lock:
            self._check_budget()

        delay = state.limits.retry_base_delay_seconds
        last_exc: BaseException | None = None
        for attempt in range(state.limits.max_retries + 1):
            ok, wait = self._can_proceed(state, tokens_estimate)
            if not ok:
                log_event(
                    self.logger,
                    logging.INFO,
                    "Throttling provider",
                    provider=provider,
                    wait_seconds=round(wait, 2),
                    attempt=attempt,
                )
                await asyncio.sleep(wait)
                continue
            try:
                result = await asyncio.wait_for(func(), timeout=timeout_seconds)
            except TimeoutError as exc:
                last_exc = APITimeoutError(
                    f"{provider} call timed out after {timeout_seconds}s."
                )
                last_exc.__cause__ = exc
            except Exception as exc:
                last_exc = exc
                log_event(
                    self.logger,
                    logging.WARNING,
                    "Provider call failed",
                    provider=provider,
                    attempt=attempt,
                    error=repr(exc),
                )
            else:
                tokens_in, tokens_out = (0, 0) if tokens_used is None else tokens_used(result)
                async with self._lock:
                    cost = self._record_usage(provider, tokens_in, tokens_out)
                    self._check_budget()
                log_event(
                    self.logger,
                    logging.INFO,
                    "Provider call ok",
                    provider=provider,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cost_usd=round(cost, 6),
                )
                return result, cost
            await asyncio.sleep(min(delay, state.limits.retry_max_delay_seconds))
            delay *= 2

        assert last_exc is not None
        raise RateLimitedError(
            f"{provider} call failed after {state.limits.max_retries + 1} attempts: {last_exc!r}"
        ) from last_exc
