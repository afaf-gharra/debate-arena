# PLAN — Architecture

## C4 Level 1: System Context

```mermaid
flowchart LR
    User([User]) -->|Topic, pings, providers| GUI[Streamlit GUI]
    User -->|Menu commands| CLI[Terminal CLI]
    GUI --> SDK[Debate SDK]
    CLI --> SDK
    SDK --> System((Debate Arena))
    System -->|HTTPS| Anthropic[Anthropic API]
    System -->|HTTPS| OpenAI[OpenAI API]
    System -->|HTTPS| Tavily[Tavily Search API]
```

## C4 Level 2: Container View

```mermaid
flowchart TB
    subgraph Host[Single Host - 3 OS Processes]
        Father[Father / Orchestrator + Judge\nasyncio supervisor]
        Pro[Pro Agent Process\nClaude]
        Con[Con Agent Process\nOpenAI]
    end
    SDK[Debate SDK Facade] --> Father
    Father <-->|JSON over stdin/stdout| Pro
    Father <-->|JSON over stdin/stdout| Con
    Pro --> Gatekeeper1[(API Gatekeeper)]
    Con --> Gatekeeper2[(API Gatekeeper)]
    Father --> Gatekeeper3[(API Gatekeeper)]
    Gatekeeper1 --> Anthropic
    Gatekeeper2 --> OpenAI
    Gatekeeper3 --> Anthropic
    Pro --> Search[Web Search Tool]
    Con --> Search
    Search --> Tavily
    Father --> Watchdog{{Watchdog}}
    Watchdog -.-> Pro
    Watchdog -.-> Con
    Father --> Logger[(FIFO Logger)]
    Father --> Transcript[(Transcripts JSONL)]
```

## Wire protocol (JSON lines over stdin/stdout)

Every message validated by `shared/protocol.py` (Pydantic) on both ends:

```json
{
  "msg_id": "uuid4",
  "from": "father | pro | con | judge",
  "to":   "father | pro | con | judge",
  "type": "system | argument | counter | verdict | keepalive | error",
  "round": 0,
  "content": "free-text body",
  "citations": [{"url": "...", "title": "...", "snippet": "..."}],
  "metadata": {"tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0}
}
```

Father is the **only** router: every Pro↔Con exchange is mediated by Father.

## Turn order

```
Father → Pro:   {type: system, content: opening prompt}
Pro    → Father: {type: argument, round: 1}
Father → Con:   {type: counter, content: <Pro's last message>}
Con    → Father: {type: argument, round: 1}
Father → Pro:   {type: counter, content: <Con's last message>}
...
(repeat until round == pings_per_side)
Father → Judge: invoke
Judge  → Father: {type: verdict, ...}
Father → SDK:    DebateResult event
```

## Architecture Decision Records (inline)

**ADR-001 — IPC mechanism: `asyncio.subprocess` + line-delimited JSON.**
Rejected alternatives: ZMQ (extra dep), gRPC (overkill), shared memory (fragile, no isolation).
Stdin/stdout is portable, debuggable (just pipe to a file), and meets the "3 processes" spec.

**ADR-002 — Two distinct providers (Claude + OpenAI).**
Guarantees real contradiction: different families have different priors/RLHF, producing
genuinely different arguments. Same-provider prompt-only contradiction was rejected as a
weaker fulfilment of the spec's "real contradiction" requirement.

**ADR-003 — Judge uses Claude.**
Independent rubric scoring requires reasoning the model is trained for; Claude's structured-
output reliability is strong. (Future: add OpenAI judge for cross-check.)

**ADR-004 — Streamlit over Tkinter/PyQt.**
Web-rendered chat bubbles, live updates, trivial screenshots for the README, minimal code.

**ADR-005 — CLI menu kept even though user requested GUI-only.**
Spec mandates terminal menu. CLI is ~50 LOC on top of the same SDK.

**ADR-006 — Gatekeeper centralises all outbound HTTP.**
Single chokepoint for rate-limit token-buckets, retry policy, $ budget, and timing telemetry.

**ADR-007 — FIFO logger over stdlib `RotatingFileHandler`.**
FIFO is required by spec: bounded files × bounded lines, oldest deleted first.

## Extensibility hooks
See `docs/EXTENSIBILITY.md` — adding a new LLM provider, a new agent role, or a new judge
metric are each ≤ 30 LOC changes via documented hooks.
