# EXTENSIBILITY

The system is designed so that the three most common extension scenarios are < 30 LOC each.

## 1. Add a new LLM provider (e.g., Gemini, GLM)

1. Create `src/debate_arena/llm_clients/gemini_client.py` subclassing `BaseLLMClient`.
   Implement `complete()`, `count_tokens()`, `estimate_cost()`.
2. Register it in `llm_clients/factory.py::CLIENT_REGISTRY`:
   ```python
   "gemini": GeminiClient,
   ```
3. Add a `gemini` block to `config/setup.json` → `providers` and to
   `config/rate_limits.json` → `providers`.
4. Point an agent at the new provider in `config/setup.json` → `agents.<role>.provider`.

No changes to agents, orchestrator, SDK, or UI required.

## 2. Add a new agent role (e.g., a `moderator` that summarises)

1. Add a persona file under `prompts/personas/<role>_persona.md`.
2. Create `src/debate_arena/agents/<role>_agent.py` subclassing `BaseAgent`. Override
   `system_prompt()` and (optionally) `extra_tools()`.
3. Register the role in `agents/runner.py::ROLE_REGISTRY`.
4. Have the orchestrator spawn the new role in `services/debate_orchestrator.py::_spawn_children`
   and route messages to it.

## 3. Add a new judge metric

1. Add the metric name and weight to `config/debate.json → judge.rubric_weights`.
2. Add the metric description to `prompts/judge_rubric.md`.
3. No code change needed — `JudgeAgent` parses weights dynamically and the Pydantic schema
   in `shared/protocol.py::Verdict` accepts arbitrary numeric scores.

## 4. Plug in a different web-search backend

1. Implement a class with `search(query: str, max_results: int) -> list[Citation]` in
   `src/debate_arena/tools/`.
2. Register it under `tools/web_search.py::SEARCH_BACKENDS`.
3. Switch `config/setup.json → web_search.primary` to the new backend id.
