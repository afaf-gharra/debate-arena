"""Father / orchestrator process.

Spawns Pro and Con as ``asyncio.subprocess`` children running
``python -m debate_arena.agents.runner --role pro|con``.

Communicates with each child over line-delimited JSON on stdin/stdout. Routes turns: opening
to Pro, then alternating COUNTER messages until ``pings_per_side`` each. After the debate
ends, invokes the in-process Judge. The whole transcript is persisted to JSONL.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import sys
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from debate_arena.agents.judge_agent import JudgeAgent, JudgeResult
from debate_arena.shared.config import (
    DebateConfig,
    SetupConfig,
    load_debate,
    load_setup,
)
from debate_arena.shared.gatekeeper import APIGatekeeper
from debate_arena.shared.logger import get_logger, log_event
from debate_arena.shared.protocol import Message, MessageType, Role

EventCallback = Callable[[dict[str, Any]], None]


@dataclass
class AgentProcess:
    role: Role
    proc: asyncio.subprocess.Process
    restarts: int = 0


@dataclass
class DebateResult:
    topic: str
    transcript: list[Message]
    verdict: JudgeResult | None
    transcript_path: Path
    elapsed_seconds: float
    pro_provider: str
    con_provider: str
    judge_provider: str
    total_cost_usd: float = 0.0
    events: list[dict[str, Any]] = field(default_factory=list)


class DebateOrchestrator:
    """The Father. Owns the debate run from end to end."""

    def __init__(
        self,
        on_event: EventCallback | None = None,
        gatekeeper: APIGatekeeper | None = None,
    ) -> None:
        self.setup: SetupConfig = load_setup()
        self.debate: DebateConfig = load_debate()
        self.gatekeeper = gatekeeper or APIGatekeeper()
        self.on_event = on_event or (lambda _e: None)
        self.logger = get_logger("debate_arena.orchestrator", process_tag="father")
        self.events: list[dict[str, Any]] = []
        self._background_tasks: set[asyncio.Task[Any]] = set()

    # ----- public API -----------------------------------------------------

    async def run(self) -> DebateResult:
        start_time = time.perf_counter()
        transcript: list[Message] = []
        pro = await self._spawn(Role.PRO)
        con = await self._spawn(Role.CON)

        try:
            opening = Message(
                **{"from": Role.FATHER.value, "to": Role.PRO.value},
                type=MessageType.SYSTEM,
                round=1,
                content=(
                    f'Debate topic: "{self.debate.topic}". '
                    f"You are arguing FOR the proposition. Begin your opening statement."
                ),
            )

            last_reply: Message | None = None
            for round_num in range(1, self.debate.pings_per_side + 1):
                # Pro turn
                pro_in = (
                    opening
                    if round_num == 1
                    else self._build_counter(Role.PRO, last_reply, round_num)
                )
                pro_reply = await self._exchange(pro, pro_in)
                transcript.append(pro_reply)
                self._emit("argument", pro_reply)

                # Con turn
                con_in = self._build_counter(Role.CON, pro_reply, round_num)
                con_reply = await self._exchange(con, con_in)
                transcript.append(con_reply)
                self._emit("argument", con_reply)

                last_reply = con_reply

            # Judge phase
            self._emit("phase", {"name": "judging"})
            judge = JudgeAgent(self.gatekeeper)
            verdict_result = await judge.judge(transcript, self.debate)
            self._emit("verdict", verdict_result)
        finally:
            await self._terminate(pro)
            await self._terminate(con)

        transcript_path = self._persist_transcript(transcript, verdict_result)
        total_cost = sum(m.metadata.cost_usd or 0.0 for m in transcript) + (
            verdict_result.metadata.cost_usd if verdict_result else 0.0
        )
        result = DebateResult(
            topic=self.debate.topic,
            transcript=transcript,
            verdict=verdict_result,
            transcript_path=transcript_path,
            elapsed_seconds=time.perf_counter() - start_time,
            pro_provider=self.setup.agents["pro"].provider,
            con_provider=self.setup.agents["con"].provider,
            judge_provider=self.setup.agents["judge"].provider,
            total_cost_usd=total_cost,
            events=list(self.events),
        )
        log_event(
            self.logger,
            logging.INFO,
            "Debate complete",
            winner=str(verdict_result.verdict.winner),
            cost_usd=total_cost,
            elapsed_seconds=result.elapsed_seconds,
        )
        return result

    # ----- subprocess management -----------------------------------------

    async def _spawn(self, role: Role) -> AgentProcess:
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["DEBATE_PROCESS_TAG"] = role.value
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "debate_arena.agents.runner",
            "--role",
            role.value,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        log_event(
            self.logger, logging.INFO, "Spawned agent", role=role.value, pid=proc.pid
        )
        # Drain stderr in the background so the buffer never fills up.
        task = asyncio.create_task(self._drain_stderr(role, proc))
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)
        return AgentProcess(role=role, proc=proc)

    async def _drain_stderr(
        self, role: Role, proc: asyncio.subprocess.Process
    ) -> None:
        assert proc.stderr is not None
        while True:
            line = await proc.stderr.readline()
            if not line:
                return
            log_event(
                self.logger,
                logging.DEBUG,
                "child stderr",
                role=role.value,
                line=line.decode("utf-8", errors="replace").rstrip(),
            )

    async def _exchange(self, agent: AgentProcess, outgoing: Message) -> Message:
        """Send one message to ``agent`` and wait for its next ARGUMENT reply."""
        attempts = 0
        max_attempts = self.setup.watchdog.max_restarts_per_child + 1
        timeout = self._reply_timeout()

        while attempts < max_attempts:
            attempts += 1
            try:
                await self._send(agent, outgoing)
                while True:
                    reply = await asyncio.wait_for(self._recv(agent), timeout=timeout)
                    # Ignore non-argument messages (e.g. keepalive) while waiting.
                    if reply.type in (
                        MessageType.ARGUMENT.value,
                        MessageType.VERDICT.value,
                    ):
                        return reply
                    if reply.type == MessageType.ERROR.value:
                        raise RuntimeError(
                            f"Agent {agent.role.value} returned error: {reply.content}"
                        )
            except (TimeoutError, ConnectionError, BrokenPipeError) as exc:
                log_event(
                    self.logger,
                    logging.WARNING,
                    "Agent unresponsive, restarting",
                    role=agent.role.value,
                    error=repr(exc),
                    attempt=attempts,
                )
                agent.restarts += 1
                if agent.restarts > self.setup.watchdog.max_restarts_per_child:
                    raise RuntimeError(
                        f"Agent {agent.role.value} exceeded restart budget"
                    ) from exc
                await self._restart(agent)
        raise RuntimeError(f"Agent {agent.role.value} failed after {max_attempts} attempts")

    def _reply_timeout(self) -> float:
        # Whichever model is biggest defines our patience.
        return max(p.request_timeout_seconds for p in self.setup.providers.values()) + 30

    async def _send(self, agent: AgentProcess, msg: Message) -> None:
        assert agent.proc.stdin is not None
        agent.proc.stdin.write((msg.to_json_line() + "\n").encode("utf-8"))
        await agent.proc.stdin.drain()

    async def _recv(self, agent: AgentProcess) -> Message:
        assert agent.proc.stdout is not None
        line = await agent.proc.stdout.readline()
        if not line:
            raise ConnectionError(f"Agent {agent.role.value} closed stdout")
        return Message.from_json_line(line.decode("utf-8", errors="replace").strip())

    async def _restart(self, agent: AgentProcess) -> None:
        await self._terminate(agent)
        new = await self._spawn(agent.role)
        agent.proc = new.proc

    async def _terminate(self, agent: AgentProcess) -> None:
        if agent.proc.returncode is not None:
            return
        try:
            agent.proc.terminate()
            await asyncio.wait_for(agent.proc.wait(), timeout=5.0)
        except (TimeoutError, ProcessLookupError):
            with contextlib.suppress(ProcessLookupError):
                agent.proc.kill()

    # ----- helpers --------------------------------------------------------

    def _build_counter(
        self, recipient: Role, prior: Message | None, round_num: int
    ) -> Message:
        if prior is None:
            content = f'Debate topic: "{self.debate.topic}". Begin.'
            msg_type = MessageType.SYSTEM
        else:
            content = prior.content
            msg_type = MessageType.COUNTER
        return Message(
            **{"from": Role.FATHER.value, "to": recipient.value},
            type=msg_type,
            round=round_num,
            content=content,
            citations=prior.citations if prior else [],
        )

    def _emit(self, kind: str, payload: Any) -> None:
        event = {"kind": kind, "ts": datetime.now(UTC).isoformat()}
        if isinstance(payload, Message):
            event["data"] = payload.model_dump(by_alias=True)
        elif isinstance(payload, JudgeResult):
            event["data"] = {
                "verdict": payload.verdict.model_dump(),
                "weighted_totals": payload.weighted_totals,
                "metadata": payload.metadata.model_dump(),
            }
        else:
            event["data"] = payload
        self.events.append(event)
        try:
            self.on_event(event)
        except Exception as exc:
            log_event(self.logger, logging.WARNING, "on_event raised", error=repr(exc))

    def _persist_transcript(
        self, transcript: list[Message], verdict: JudgeResult | None
    ) -> Path:
        out_dir = (Path(__file__).resolve().parents[3]) / self.setup.paths.transcripts_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        path = out_dir / f"debate-{ts}.jsonl"
        with path.open("w", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {
                        "kind": "header",
                        "topic": self.debate.topic,
                        "pings_per_side": self.debate.pings_per_side,
                        "providers": {
                            "pro": self.setup.agents["pro"].provider,
                            "con": self.setup.agents["con"].provider,
                            "judge": self.setup.agents["judge"].provider,
                        },
                        "started_at": ts,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            for m in transcript:
                f.write(
                    json.dumps(
                        {"kind": "message", **m.model_dump(by_alias=True)},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            if verdict:
                f.write(
                    json.dumps(
                        {
                            "kind": "verdict",
                            "verdict": verdict.verdict.model_dump(),
                            "weighted_totals": verdict.weighted_totals,
                            "metadata": verdict.metadata.model_dump(),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        log_event(self.logger, logging.INFO, "Transcript saved", path=str(path))
        return path


async def stream_events(orchestrator: DebateOrchestrator) -> AsyncIterator[dict[str, Any]]:
    """Helper for SDK streaming: run orchestrator while yielding events via a queue."""
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    sentinel: dict[str, Any] = {"kind": "__end__"}

    def push(e: dict[str, Any]) -> None:
        queue.put_nowait(e)

    orchestrator.on_event = push
    task = asyncio.create_task(orchestrator.run())

    async def watcher() -> None:
        try:
            await task
        finally:
            queue.put_nowait(sentinel)

    asyncio.create_task(watcher())  # noqa: RUF006 - task lifetime tied to outer task
    while True:
        event = await queue.get()
        if event is sentinel:
            break
        yield event
    # Surface any orchestrator exception
    await task
