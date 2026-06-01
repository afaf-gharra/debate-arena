"""Con debater agent (argues AGAINST the proposition)."""

from __future__ import annotations

from debate_arena.agents.base_agent import BaseAgent, load_persona
from debate_arena.llm_clients.base import LLMMessage
from debate_arena.shared.config import load_debate
from debate_arena.shared.protocol import Message, MessageType, Role


class ConAgent(BaseAgent):
    role = Role.CON

    def system_prompt(self) -> str:
        debate = load_debate()
        return (
            f"{load_persona(Role.CON)}\n\n"
            f"DEBATE TOPIC: {debate.topic}\n"
            f"WORD BUDGET PER PING: {debate.ping_max_words}.\n"
            f"REQUIRED CITATIONS PER PING: at least {debate.min_citations_per_ping}.\n"
        )

    async def respond(self, incoming: Message) -> Message:
        debate = load_debate()
        is_opening = incoming.type == MessageType.SYSTEM.value
        query_seed = debate.topic if is_opening else incoming.content[:300]
        citations = await self.web_search(f"arguments against: {query_seed}")
        evidence = self.format_citations_for_prompt(citations)

        user_block = (
            f"Round {incoming.round} of {debate.pings_per_side}.\n"
            + ("This is your opening rebuttal.\n" if is_opening else "")
            + (
                ""
                if is_opening
                else f"Your opponent (Pro) just said:\n---\n{incoming.content}\n---\n"
            )
            + f"\nWeb-search results to ground your argument (cite by [n]):\n{evidence}\n\n"
            f"Write your argument now (max {debate.ping_max_words} words). "
            "Reply with the argument text only."
        )

        text, meta = await self.llm_complete(
            [
                LLMMessage(role="system", content=self.system_prompt()),
                LLMMessage(role="user", content=user_block),
            ]
        )

        return Message(
            **{"from": self.role.value, "to": Role.FATHER.value},
            type=MessageType.ARGUMENT,
            round=incoming.round,
            content=text,
            citations=citations,
            metadata=meta,
        )
