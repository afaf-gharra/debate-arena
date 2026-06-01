# Debate Arena

[![Tests](https://img.shields.io/badge/tests-57%20passed-brightgreen)](#tests--quality)
[![Coverage](https://img.shields.io/badge/coverage-89.91%25-brightgreen)](#tests--quality)
[![Python](https://img.shields.io/badge/python-3.12-blue)](.python-version)
[![License](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

Multi-process AI debate system. **Father (Judge)** orchestrates a structured debate between
**Pro (Claude)** and **Con (OpenAI)**, who research the topic with **Tavily** (with
**DuckDuckGo** fallback) and back every claim with citations. The Judge scores both sides on
a five-criterion rubric, breaks ties deterministically, and persists a tamper-evident JSONL
transcript.

> Assignment 02 — AI Agents (debate edition). See [docs/PRD.md](docs/PRD.md) for the product
> requirements and [docs/PLAN.md](docs/PLAN.md) for the architecture.

---

## Table of contents
1. [Highlights](#highlights)
2. [Architecture](#architecture)
3. [Quick start](#quick-start)
4. [Configuration](#configuration)
5. [Two UIs](#two-uis-streamlit-or-cli)
6. [Tests & quality](#tests--quality)
7. [Costs](#costs)
8. [Repository map](#repository-map)
9. [Extending the system](#extending-the-system)
10. [License](#license)

---

## Highlights

- **Multi-process by design.** Pro and Con run as real OS subprocesses
  (`python -m debate_arena.agents.runner --role pro|con`) speaking line-delimited JSON over
  stdin/stdout. Father is the orchestrator; Judge runs in-process.
- **Two LLM providers, one wire format.** Pro = Claude Sonnet 4.5, Con = GPT-4o-mini, Judge =
  Claude. Adding a third provider is one entry in `CLIENT_REGISTRY`.
- **Web search with graceful fallback.** Tavily primary, DuckDuckGo fallback. Both go through
  the same gatekeeper for retries, timeouts, and rate limits.
- **Strict, validated wire protocol.** Pydantic v2 models with `from`/`to` aliases; round-trip
  tested.
- **APIGatekeeper.** Token-bucket rate limits, exponential backoff with jitter, hard
  per-call timeout, monthly USD budget — all loaded from JSON.
- **Watchdog.** Keep-alive pings; bounded auto-restart on missed beats.
- **FIFO logger.** Bounded number of files, bounded lines per file, JSON line format,
  per-process tag.
- **Two UIs over one SDK.** Streamlit chat UI + Rich CLI menu, both wrap the same `DebateSDK`.
- **89.91% test coverage** (gate: ≥85%) including a real-subprocess integration test that
  runs a full debate end-to-end with stubbed LLMs.

---

## Architecture

```
                ┌─────────────────────────────┐
                │       UI (Streamlit / CLI)  │
                └──────────────┬──────────────┘
                               │ DebateSDK
                ┌──────────────▼──────────────┐
                │ Father (DebateOrchestrator) │◄──── Judge (in-process)
                │ • spawn / supervise         │      • rubric scoring
                │ • route turns               │      • tiebreak
                │ • persist transcript        │      • JSON verdict
                └─┬────────────────────────┬──┘
                  │ JSON over stdin/stdout │
        ┌─────────▼────────┐      ┌────────▼─────────┐
        │ Pro  (subprocess)│      │ Con  (subprocess)│
        │ Claude Sonnet 4.5│      │  GPT-4o-mini     │
        └─────────┬────────┘      └────────┬─────────┘
                  │                         │
                  └──────► Web search ◄─────┘
                           Tavily → DuckDuckGo (fallback)
                           via APIGatekeeper
```

Cross-cutting infrastructure: `shared/config.py` (typed JSON loaders),
`shared/protocol.py` (Pydantic wire schema), `shared/gatekeeper.py` (rate / retry / budget),
`shared/watchdog.py` (keep-alive + restart), `shared/logger.py` (FIFO JSONL).

---

## Quick start

### Prerequisites
- Python **3.12**
- [`uv`](https://docs.astral.sh/uv/) (fast Python package manager)
- API keys for Anthropic and OpenAI; a Tavily key is optional (DuckDuckGo fallback works
  without one)

### Install

```powershell
# clone, then:
uv sync                         # creates .venv and installs everything
Copy-Item .env.example .env     # then edit .env and paste your keys
```

`.env`:

```env
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
TAVILY_API_KEY=tvly-...        # optional
```

### Run the GUI (recommended)

```powershell
uv run streamlit run src/debate_arena/ui/streamlit_app.py
```

Open http://localhost:8501. Pick a topic from the sidebar (or use the configured default),
press **Start debate**, and watch each ping arrive in real time with citations and a verdict
card at the end.

### Run the CLI

```powershell
uv run debate-cli
```

A Rich-based menu lets you inspect the configuration, stream a debate to the terminal with
colored panels per role, list saved transcripts, or quit.

---

## Configuration

All knobs live in `config/*.json` — **no hardcoded values in code**. Reload happens via
the typed Pydantic loaders in `shared/config.py`.

| File                            | What it controls |
|---------------------------------|------------------|
| `config/setup.json`             | Provider models, agent role → provider, watchdog thresholds, paths. |
| `config/debate.json`            | Topic, rounds per side, word budgets, citation rules, judge rubric weights & tiebreak order. |
| `config/rate_limits.json`       | Per-provider token bucket rates, retries, timeouts, monthly USD budget. |
| `config/logging_config.json`    | Log level, directory, max files, max lines per file. |
| `prompts/personas/*.md`         | Pro / Con system prompts. |
| `prompts/judge_rubric.md`       | Judge system prompt + rubric. |

Each loader fails fast with a Pydantic validation error if a config drifts.

---

## Two UIs (Streamlit or CLI)

Both UIs depend **only** on `debate_arena.sdk.DebateSDK` — never on the orchestrator
directly. This guarantees the engine has zero presentation logic, and that a third UI (e.g.
HTTP API) is a one-file addition.

| Capability               | Streamlit                       | CLI                       |
|--------------------------|---------------------------------|---------------------------|
| Live streaming           | ✅ chat bubbles                 | ✅ Rich panels            |
| Citations                | ✅ expander per message         | ✅ inline                 |
| Per-message metadata     | ✅ tokens / cost / model        | ✅ tokens / cost / model  |
| Verdict card             | ✅ progress bars                | ✅ scores table           |
| Transcript browser       | (links file path)               | ✅ menu option            |

---

## Tests & quality

```powershell
uv run pytest                                        # 57 tests, ≈90s on Windows
uv run pytest --cov=debate_arena --cov-fail-under=85 # 89.91% coverage
uv run ruff check .                                  # all checks pass
```

**What's covered**

- Wire protocol round-trips, `Role` / `MessageType` enum stability.
- Config loaders: required fields, paths, defaults.
- Logger: FIFO file rotation respects `max_files × max_lines`.
- Gatekeeper: cost recording, retry-then-succeed, retries-exhausted, timeouts, budget cap.
- Watchdog: heartbeat prevents restart, missed heartbeats trigger restart, `max_restarts`
  is honoured.
- Web search: primary success, fallback path, all-failed empty path; direct backend tests
  for Tavily and DDG with real result-shape mapping.
- LLM clients: missing API key, token counting, message-splitting, end-to-end happy path
  through a fake transport.
- Judge: JSON extraction with extra prose, tiebreak by rubric order, end-to-end scoring.
- Pro / Con agents: opening, counter, keepalive, unknown message handling, persona
  injection.
- SDK: blocking `run_debate` and async `stream_debate` against stubbed LLMs.
- **Integration**: a real subprocess `Father → Pro → Con → Judge` debate using the
  `DEBATE_STUB_LLM=1` runner switch — no network, ≈4 seconds.

---

## Costs

The pricing model (per 1 M tokens, USD) lives in [docs/COSTS.md](docs/COSTS.md). A full
10-ping debate is budgeted at roughly **$0.10**, comfortably under the
`monthly_budget_usd` hard cap (default `5.00`) enforced by the gatekeeper. Each `Message`
already carries `tokens_in / tokens_out / cost_usd` in its metadata, so the Streamlit UI and
the saved transcript both expose the actuals at run-time.

---

## Repository map

```
.
├── config/                     # JSON config (loaded at startup, validated by Pydantic)
├── docs/                       # PRD, PLAN, COSTS, EXTENSIBILITY, TODO
├── prompts/                    # versioned prompts: personas, judge rubric, PROMPTS_BOOK.md
├── src/debate_arena/
│   ├── agents/                 # base_agent, pro_agent, con_agent, judge_agent, runner
│   ├── llm_clients/            # base, claude_client, openai_client, factory
│   ├── services/               # debate_orchestrator (Father)
│   ├── sdk/                    # DebateSDK + typed events
│   ├── shared/                 # config, protocol, gatekeeper, watchdog, logger, version
│   ├── tools/                  # web_search (Tavily + DDG)
│   └── ui/                     # streamlit_app, cli
├── tests/                      # 57 tests, 89.91% coverage
├── transcripts/                # JSONL transcripts written per run
├── logs/                       # per-process JSONL logs
├── pyproject.toml              # deps, scripts, pytest, coverage
├── ruff.toml                   # lint config
└── README.md                   # you are here
```

---

## Extending the system

See [docs/EXTENSIBILITY.md](docs/EXTENSIBILITY.md) for the full guide. The short version:

- **New LLM provider**: implement `BaseLLMClient.complete()` and register the class in
  `llm_clients/factory.CLIENT_REGISTRY`.
- **New search backend**: add an `async def my_backend(query, max_results) -> list[Citation]`
  function and put it in `tools/web_search.SEARCH_BACKENDS`.
- **New UI**: depend on `DebateSDK`, call `sdk.stream_debate()` (async) or
  `sdk.run_debate()` (blocking). Do not import the orchestrator directly.
- **New agent role**: subclass `BaseAgent`, set `role: Role`, implement `respond()`. Wire it
  into `runner.AGENTS` and `setup.json::agents`.

---

## License

[MIT](LICENSE).
