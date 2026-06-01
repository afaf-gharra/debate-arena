# PRD — Debate Arena

## Vision
A small, reliable, multi-process AI system in which a **Father (Judge)** orchestrates a structured
debate between two child agents — **Pro** (Claude) and **Con** (OpenAI) — and declares a winner
based on a transparent persuasiveness rubric. Built to demonstrate clean OOP, IPC, prompt
engineering, and production-grade engineering discipline (gatekeeper, watchdog, FIFO logger,
TDD, CI) on top of two contradicting LLM backends.

## Goals
1. Run a complete debate of **10 pings per side** end-to-end on the topic *"Does God exist?"*.
2. Every agent runs as its **own OS process**, communicating only through JSON messages routed
   by the Father.
3. Every argument must include **at least one citation** obtained via a mandatory `web_search`
   tool — wired through both LLM SDKs as tool-use.
4. Father (Judge) declares a winner with a numeric rubric. **Never ties.**
5. The whole system is consumed through an **SDK façade**; both a **Streamlit GUI** and a
   **terminal CLI menu** sit on top of it (zero business logic outside the SDK).
6. **Quality gates**: Ruff zero violations, pytest ≥ 85 % coverage, GitHub Actions CI green.

## Non-goals
- Voice I/O, multi-language UI, persistent database, Docker packaging, multi-user concurrency.

## Personas / Users
- **Course evaluator** — runs the Streamlit app once, watches a debate, inspects the verdict and transcript.
- **Developer/teammate** — extends the system with a new agent role or LLM provider via documented hooks.

## Key user journeys
1. *Watch a debate.* Open Streamlit → pick topic / pings / providers → click Start →
   see live chat bubbles with citations → see the Judge's verdict card.
2. *Review past debates.* CLI menu → "view past transcripts" → pick a JSONL file → see verdict.
3. *Audit costs.* CLI menu → "view costs" → table of tokens & $ per debate run.

## KPIs / Success criteria
- Demo run completes 10×2 pings without manual intervention, in ≤ 5 minutes wall-time.
- Total cost of a single demo run ≤ $1.00.
- 100 % of pings include ≥ 1 citation.
- Watchdog auto-restarts a killed child process within `keepalive_interval × 3` seconds.
- Coverage ≥ 85 %, Ruff = 0 violations, CI green.

## Risks & mitigations
| Risk                                            | Mitigation                                                                 |
|-------------------------------------------------|----------------------------------------------------------------------------|
| LLM provider rate-limits during demo            | API Gatekeeper with token-bucket + exponential retry                        |
| Child process crash                             | Watchdog with keep-alive + auto-restart (capped)                            |
| Unbounded log growth                            | FIFO logger (configurable max files × max lines)                            |
| Cost overruns                                   | Monthly $ budget in `rate_limits.json`; gatekeeper hard-stops at the cap   |
| Web search unavailable                          | Tavily primary, DuckDuckGo fallback                                         |
| Judge produces a tie                            | Rubric tiebreak order in `debate.json`; validated by Pydantic at parse time |
| Secret leakage                                  | `.env.example` only; `.env` in `.gitignore`; Ruff `S` rules                  |
