# COSTS — Token & Pricing Analysis

> Source pricing (USD per 1 M tokens) as configured in `config/rate_limits.json`. Update both
> files in lockstep if the providers change their rates.

## Per-model rates

| Provider  | Model              | Input ($/1M tok) | Output ($/1M tok) |
|-----------|--------------------|-------------------|--------------------|
| Anthropic | claude-sonnet-4-5  | 3.00              | 15.00              |
| OpenAI    | gpt-4o-mini        | 0.15              | 0.60               |
| Tavily    | search             | $0 (free tier ≤ 1000/month, then $0.004/search) |

## Per-debate budget envelope

A full debate = `pings_per_side × 2` LLM calls per debater + 1 judge call + search calls.

Assumptions for a 10-ping debate:
- Each ping: ~800 input tokens (history) + ~300 output tokens
- Judge: ~5000 input tokens + ~500 output tokens
- 2 searches per ping (one per side) → 40 searches total

| Item            | Tokens in | Tokens out | Cost (USD) |
|-----------------|-----------|------------|-------------|
| Pro × 10 (Claude)  | 8 000     | 3 000      | 0.069      |
| Con × 10 (OpenAI)  | 8 000     | 3 000      | 0.0030     |
| Judge × 1 (Claude) | 5 000     | 500        | 0.023      |
| Tavily × 40 (free) | —         | —          | 0.000      |
| **Total per run**  |           |            | **≈ $0.10** |

A worst-case run (longer pings, more history) stays well under **$1.00**, comfortably below
the `monthly_budget_usd: 5.00` hard cap enforced by the Gatekeeper.

## Live measurement

Every API call records `tokens_in`, `tokens_out`, `cost_usd` in the message `metadata`. After
a run, `DebateSDK.cost_summary()` aggregates them into a per-provider table written to
`transcripts/<session>.costs.json`. See README "Costs" section for actuals.
