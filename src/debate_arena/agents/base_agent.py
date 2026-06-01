"""Shared base class and mixins for debate agents.

Each agent is its own OS process. ``BaseAgent.run`` reads JSON messages from stdin and writes
JSON messages to stdout. Stderr is reserved for human-readable diagnostics.

To keep the wire clean we:
- Search the web BEFORE the LLM call (rather than relying on multi-turn tool use across two
  different SDKs). The system still "uses the web_search tool" — it is the *agent* that invokes
  it. Results are injected into the LLM prompt as context, and the LLM is required to cite them.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from abc import ABC, abstractmethod
from pathlib import Path

from debate_arena.llm_clients.base import BaseLLMClient, LLMMessage
from debate_arena.llm_clients.factory import make_client
from debate_arena.shared.config import load_setup, repo_root
from debate_arena.shared.gatekeeper import APIGatekeeper
from debate_arena.shared.logger import get_logger, log_event
from debate_arena.shared.protocol import Citation, Message, MessageType, Metadata, Role
from debate_arena.tools.web_search import WebSearchTool


def read_text_file(relative_path: str) -> str:
    """Read a UTF-8 text file relative to the repo root."""
    path = (repo_root() / relative_path).resolve()
    return path.read_text(encoding="utf-8")


class WebSearchMixin:
    """Adds a ``web_search`` helper to any agent that mixes it in."""

    web_search_tool: WebSearchTool

    async def web_search(self, query: str) -> list[Citation]:
        return await self.web_search_tool.search(query)


class CitationFormattingMixin:
    """Formats a list of citations into a snippet suitable for prompt injection."""

    @staticmethod
    def format_citations_for_prompt(citations: list[Citation]) -> str:
        if not citations:
            return "(no web search results found)"
        lines = []
        for i, c in enumerate(citations, 1):
            lines.append(f"[{i}] {c.title} — {c.url}\n    {c.snippet}")
        return "\n".join(lines)


class BaseAgent(WebSearchMixin, CitationFormattingMixin, ABC):
    """Base class for Pro / Con / Judge agents."""

    role: Role  # set by subclass

    def __init__(self, gatekeeper: APIGatekeeper | None = None) -> None:
        self.gatekeeper = gatekeeper or APIGatekeeper()
        self.setup = load_setup()
        provider = self.setup.agents[self.role.value].provider
        self.llm: BaseLLMClient = make_client(provider, self.gatekeeper)
        self.web_search_tool = WebSearchTool(self.gatekeeper)
        self.logger = get_logger(
            f"debate_arena.agent.{self.role.value}", process_tag=self.role.value
        )

    # ----- system prompt --------------------------------------------------

    @abstractmethod
    def system_prompt(self) -> str: ...

    # ----- message handling ----------------------------------------------

    async def handle(self, incoming: Message) -> Message | None:
        """Process one incoming message. Return a reply Message, or None to ignore."""
        if incoming.type == MessageType.KEEPALIVE.value:
            return Message(
                **{"from": self.role.value, "to": Role.FATHER.value},
                type=MessageType.KEEPALIVE,
                content="alive",
            )
        if incoming.type in (MessageType.SYSTEM.value, MessageType.COUNTER.value):
            return await self.respond(incoming)
        log_event(
            self.logger,
            logging.WARNING,
            "Ignoring unknown message type",
            type=incoming.type,
        )
        return None

    @abstractmethod
    async def respond(self, incoming: Message) -> Message: ...

    # ----- run loop -------------------------------------------------------

    async def run(self) -> None:
        log_event(self.logger, logging.INFO, "Agent starting", role=self.role.value)
        loop = asyncio.get_running_loop()
        while True:
            # Read stdin in a worker thread for Windows compatibility (ProactorEventLoop
            # cannot ``connect_read_pipe`` on stdin).
            line = await loop.run_in_executor(None, sys.stdin.readline)
            if not line:
                log_event(self.logger, logging.INFO, "stdin closed; agent exiting")
                return
            line = line.strip()
            if not line:
                continue
            try:
                incoming = Message.from_json_line(line)
            except Exception as exc:
                log_event(
                    self.logger,
                    logging.ERROR,
                    "Failed to parse incoming message",
                    error=repr(exc),
                    raw=line[:200],
                )
                continue
            try:
                reply = await self.handle(incoming)
            except Exception as exc:
                log_event(
                    self.logger, logging.ERROR, "Handler raised", error=repr(exc)
                )
                reply = Message(
                    **{"from": self.role.value, "to": Role.FATHER.value},
                    type=MessageType.ERROR,
                    content=f"{type(exc).__name__}: {exc}",
                )
            if reply is not None:
                sys.stdout.write(reply.to_json_line() + "\n")
                sys.stdout.flush()

    # ----- helpers --------------------------------------------------------

    async def llm_complete(self, messages: list[LLMMessage]) -> tuple[str, Metadata]:
        response = await self.llm.complete(messages)
        meta = Metadata(
            tokens_in=response.tokens_in,
            tokens_out=response.tokens_out,
            cost_usd=response.cost_usd,
            provider=response.provider,
            model=response.model,
        )
        return response.text, meta


def load_persona(role: Role) -> str:
    setup = load_setup()
    persona_file = setup.agents[role.value].persona_file
    if not persona_file:
        return ""
    return Path(repo_root() / persona_file).read_text(encoding="utf-8")


def load_rubric() -> str:
    setup = load_setup()
    rubric_file = setup.agents[Role.JUDGE.value].rubric_file
    if not rubric_file:
        return ""
    return Path(repo_root() / rubric_file).read_text(encoding="utf-8")
