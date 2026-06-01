# TODO

## Phase 0 — Skeleton & governance
- [x] `pyproject.toml`, `ruff.toml`, `.gitignore`, `.env.example`, `LICENSE`
- [x] `config/{setup,rate_limits,logging_config,debate}.json`
- [x] `prompts/personas/{pro_persona,con_persona}.md`, `prompts/judge_rubric.md`
- [x] `docs/{PRD,PLAN,TODO,COSTS,EXTENSIBILITY}.md`
- [x] `.github/workflows/ci.yml`

## Phase 1 — Shared infrastructure (TDD)
- [ ] `shared/version.py`
- [ ] `shared/config.py` (Pydantic-validated loader)
- [ ] `shared/logger.py` (FIFO)
- [ ] `shared/gatekeeper.py` (token-bucket, retry, budget, timeout)
- [ ] `shared/watchdog.py` (keep-alive supervisor)
- [ ] `shared/protocol.py` (Pydantic wire schema)
- [ ] Unit tests for each above

## Phase 2 — LLM clients
- [ ] `llm_clients/base.py` (`BaseLLMClient` ABC)
- [ ] `llm_clients/claude_client.py`
- [ ] `llm_clients/openai_client.py`
- [ ] `llm_clients/factory.py`
- [ ] `tools/web_search.py` (Tavily + DuckDuckGo fallback)
- [ ] Unit tests with mocked SDKs

## Phase 3 — Agents
- [ ] `agents/base_agent.py` + mixins
- [ ] `agents/pro_agent.py`
- [ ] `agents/con_agent.py`
- [ ] `agents/judge_agent.py`
- [ ] `agents/runner.py` (entry point per role)

## Phase 4 — Orchestrator + SDK
- [ ] `services/debate_orchestrator.py`
- [ ] `sdk/sdk.py`
- [ ] `sdk/events.py`
- [ ] Integration test: end-to-end with stubbed LLM

## Phase 5 — UIs
- [ ] `gui/streamlit_app.py`
- [ ] `cli/menu.py`

## Phase 6 — Quality, demo, submit
- [ ] Coverage ≥ 85 %
- [ ] Ruff zero violations
- [ ] CI green on main
- [ ] Real end-to-end run; capture transcript + screenshots
- [ ] `README.md` with Session-1 transcript, screenshots, costs
- [ ] `prompts/PROMPTS_BOOK.md` versioned
- [ ] Tag `v1.00`, push public GitHub
- [ ] Both partners submit Moodle entry pointing to same repo URL
