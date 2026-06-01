"""Judge — runs in the Father process. Scores the debate and declares a winner (no ties)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from debate_arena.agents.base_agent import load_rubric
from debate_arena.llm_clients.base import LLMMessage
from debate_arena.llm_clients.factory import make_client
from debate_arena.shared.config import DebateConfig, load_debate, load_setup
from debate_arena.shared.gatekeeper import APIGatekeeper
from debate_arena.shared.protocol import Message, Metadata, RubricScores, Verdict


@dataclass
class JudgeResult:
    verdict: Verdict
    metadata: Metadata
    weighted_totals: dict[str, float]


_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


def _extract_json(text: str) -> dict:
    """Pull a JSON object out of a possibly-messy model response."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = _JSON_BLOCK_RE.search(text)
    if not match:
        raise ValueError(f"No JSON object found in judge response:\n{text[:500]}")
    return json.loads(match.group(0))


def _weighted_totals(
    verdict: Verdict, weights: dict[str, float]
) -> dict[str, float]:
    out: dict[str, float] = {}
    for side, scores in verdict.scores.items():
        out[side] = sum(weights.get(k, 0.0) * v for k, v in scores.as_dict().items())
    return out


def _apply_tiebreak(
    verdict: Verdict, totals: dict[str, float], tiebreak_order: list[str]
) -> Verdict:
    pro_total, con_total = totals.get("pro", 0.0), totals.get("con", 0.0)
    if abs(pro_total - con_total) > 1e-6:
        winner = "pro" if pro_total > con_total else "con"
    else:
        winner = None
        for criterion in tiebreak_order:
            pro_score = verdict.scores["pro"].as_dict().get(criterion, 0.0)
            con_score = verdict.scores["con"].as_dict().get(criterion, 0.0)
            if pro_score != con_score:
                winner = "pro" if pro_score > con_score else "con"
                break
        if winner is None:
            # Absolute last resort: pro wins by alphabetical convention. Never a tie.
            winner = "pro"
    return Verdict(scores=verdict.scores, winner=winner, rationale=verdict.rationale)


class JudgeAgent:
    """In-process judge. Owned by the orchestrator (Father)."""

    def __init__(self, gatekeeper: APIGatekeeper) -> None:
        self.gatekeeper = gatekeeper
        self.setup = load_setup()
        provider = self.setup.agents["judge"].provider
        self.llm = make_client(provider, gatekeeper)

    def _system_prompt(self) -> str:
        return load_rubric()

    @staticmethod
    def _format_transcript(history: list[Message]) -> str:
        lines: list[str] = []
        for m in history:
            side = m.sender.upper() if isinstance(m.sender, str) else m.sender.value.upper()
            cites = (
                "\n   citations: " + "; ".join(c.url for c in m.citations)
                if m.citations
                else ""
            )
            lines.append(f"[round {m.round}] {side}: {m.content}{cites}")
        return "\n\n".join(lines)

    async def judge(
        self, history: list[Message], debate: DebateConfig | None = None
    ) -> JudgeResult:
        debate = debate or load_debate()
        transcript = self._format_transcript(history)
        user = (
            f'Topic: "{debate.topic}".\n'
            f"Below is the full {debate.pings_per_side}-ping debate. "
            f"Score each side on the rubric and declare a winner. "
            f"NEVER tie — apply the tiebreak order. Reply with the JSON object only.\n\n"
            f"=== TRANSCRIPT ===\n{transcript}\n=== END TRANSCRIPT ==="
        )

        response = await self.llm.complete(
            [
                LLMMessage(role="system", content=self._system_prompt()),
                LLMMessage(role="user", content=user),
            ]
        )
        data = _extract_json(response.text)

        # Coerce sub-score dicts to RubricScores objects.
        for side in ("pro", "con"):
            if side in data.get("scores", {}) and isinstance(data["scores"][side], dict):
                data["scores"][side] = RubricScores.model_validate(data["scores"][side])

        verdict = Verdict.model_validate(data)
        totals = _weighted_totals(verdict, debate.judge.rubric_weights)
        verdict = _apply_tiebreak(verdict, totals, debate.judge.tiebreak_order)

        meta = Metadata(
            tokens_in=response.tokens_in,
            tokens_out=response.tokens_out,
            cost_usd=response.cost_usd,
            provider=response.provider,
            model=response.model,
        )
        return JudgeResult(verdict=verdict, metadata=meta, weighted_totals=totals)
