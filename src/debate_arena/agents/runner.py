"""Entry point that spawns the right agent class based on ``--role``.

Used by the orchestrator: each child process invokes
``python -m debate_arena.agents.runner --role pro``.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from debate_arena.agents.base_agent import BaseAgent
from debate_arena.agents.con_agent import ConAgent
from debate_arena.agents.pro_agent import ProAgent

ROLE_REGISTRY: dict[str, type[BaseAgent]] = {
    "pro": ProAgent,
    "con": ConAgent,
}


def _install_stubs() -> None:
    """Replace the LLM client and web search with deterministic stubs (for tests/CI)."""
    from debate_arena.agents import base_agent as base_agent_mod
    from debate_arena.llm_clients.base import LLMResponse
    from debate_arena.shared.protocol import Citation
    from debate_arena.tools import web_search as ws_mod

    class _Stub:
        provider_name = "stub"
        model = "stub-1"

        async def complete(self, messages, *, tools=None):
            role = os.environ.get("DEBATE_PROCESS_TAG", "agent")
            return LLMResponse(
                text=f"Stubbed {role} argument citing [1].",
                tokens_in=10,
                tokens_out=20,
                cost_usd=0.0,
                provider="stub",
                model="stub-1",
            )

        def count_tokens(self, text):
            return max(1, len(text) // 4)

    base_agent_mod.make_client = lambda *_a, **_k: _Stub()  # type: ignore[assignment]

    async def _fake_search(self, query):
        return [Citation(url="https://stub.example", title="Stub", snippet="snip")]

    ws_mod.WebSearchTool.search = _fake_search  # type: ignore[assignment]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a single debate agent process.")
    parser.add_argument("--role", required=True, choices=sorted(ROLE_REGISTRY))
    args = parser.parse_args()

    # Tag this process's log file by role so we can separate Pro/Con/Father logs.
    os.environ["DEBATE_PROCESS_TAG"] = args.role

    if os.environ.get("DEBATE_STUB_LLM") == "1":
        _install_stubs()

    agent_cls = ROLE_REGISTRY[args.role]
    try:
        asyncio.run(agent_cls().run())
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
