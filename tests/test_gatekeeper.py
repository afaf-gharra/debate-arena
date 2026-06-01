from __future__ import annotations

import asyncio

import pytest

from debate_arena.shared.gatekeeper import (
    APIGatekeeper,
    BudgetExceededError,
    RateLimitedError,
)

pytestmark = pytest.mark.asyncio


async def test_call_records_cost(temp_config_dir) -> None:
    gk = APIGatekeeper()

    async def fake() -> str:
        return "ok"

    result, cost = await gk.call(
        "claude",
        fake,
        timeout_seconds=5,
        tokens_used=lambda _r: (100, 200),
    )
    assert result == "ok"
    assert cost > 0
    assert gk.spent_usd == cost


async def test_unknown_provider_raises(temp_config_dir) -> None:
    gk = APIGatekeeper()

    async def fake() -> int:
        return 1

    with pytest.raises(ValueError):
        await gk.call("nope", fake, timeout_seconds=1)


async def test_retry_then_succeed(temp_config_dir) -> None:
    gk = APIGatekeeper()
    attempts = {"n": 0}

    async def flaky() -> str:
        attempts["n"] += 1
        if attempts["n"] < 2:
            raise RuntimeError("transient")
        return "ok"

    result, _ = await gk.call(
        "claude", flaky, timeout_seconds=5, tokens_used=lambda _r: (1, 1)
    )
    assert result == "ok"
    assert attempts["n"] == 2


async def test_retries_exhausted(temp_config_dir) -> None:
    gk = APIGatekeeper()

    async def always_fail() -> str:
        raise RuntimeError("permanent")

    with pytest.raises(RateLimitedError):
        await gk.call("claude", always_fail, timeout_seconds=2)


async def test_timeout(temp_config_dir) -> None:
    gk = APIGatekeeper()

    async def slow() -> str:
        await asyncio.sleep(2)
        return "ok"

    with pytest.raises(RateLimitedError):
        await gk.call("claude", slow, timeout_seconds=0.05)


async def test_budget_blocks_calls(temp_config_dir, write_config) -> None:
    rl = {
        "monthly_budget_usd": 0.000001,
        "providers": {
            "claude": {
                "requests_per_minute": 30,
                "tokens_per_minute": 80000,
                "input_price_per_1k_tokens_usd": 0.003,
                "output_price_per_1k_tokens_usd": 0.015,
                "max_retries": 0,
                "retry_base_delay_seconds": 0,
                "retry_max_delay_seconds": 0,
            }
        },
    }
    write_config("rate_limits.json", rl)
    gk = APIGatekeeper()

    async def fake() -> str:
        return "x"

    # First call exceeds the tiny budget after recording usage.
    with pytest.raises(BudgetExceededError):
        await gk.call(
            "claude", fake, timeout_seconds=2, tokens_used=lambda _r: (1000, 1000)
        )
