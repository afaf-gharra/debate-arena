from __future__ import annotations

import asyncio

import pytest

from debate_arena.shared.watchdog import Watchdog, WatchdogError

pytestmark = pytest.mark.asyncio


async def test_heartbeat_prevents_restart(temp_config_dir) -> None:
    wd = Watchdog(0.05, 2, 1)
    respawned = {"n": 0}

    async def respawn() -> None:
        respawned["n"] += 1

    wd.register("kid", respawn)
    task = asyncio.create_task(wd.run())
    for _ in range(8):
        await asyncio.sleep(0.04)
        wd.heartbeat("kid")
    wd.stop()
    await task
    assert respawned["n"] == 0


async def test_missed_heartbeat_triggers_restart(temp_config_dir) -> None:
    wd = Watchdog(0.02, 2, 100)  # large restart budget so the test never trips it
    respawned = {"n": 0}

    async def respawn() -> None:
        respawned["n"] += 1

    wd.register("kid", respawn)
    task = asyncio.create_task(wd.run())
    await asyncio.sleep(0.20)
    wd.stop()
    await task
    assert respawned["n"] >= 1


async def test_exceeds_max_restarts_raises(temp_config_dir) -> None:
    wd = Watchdog(0.02, 1, 1)

    async def respawn() -> None:
        return None

    wd.register("kid", respawn)
    with pytest.raises(WatchdogError):
        await asyncio.wait_for(wd.run(), timeout=2.0)
