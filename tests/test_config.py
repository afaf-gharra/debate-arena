from __future__ import annotations

import pytest

from debate_arena.shared.config import (
    clear_cache,
    load_debate,
    load_logging,
    load_rate_limits,
    load_setup,
    repo_root,
)


def test_repo_root_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEBATE_REPO_ROOT", raising=False)
    assert (repo_root() / "pyproject.toml").is_file()


def test_load_setup(temp_config_dir) -> None:
    setup = load_setup()
    assert "claude" in setup.providers
    assert setup.agents["pro"].provider == "claude"
    assert setup.agents["con"].provider == "openai"


def test_load_rate_limits_includes_search_backends(temp_config_dir) -> None:
    rl = load_rate_limits()
    assert "tavily" in rl.providers
    assert "duckduckgo" in rl.providers


def test_load_logging(temp_config_dir) -> None:
    lg = load_logging()
    assert lg.max_files > 0
    assert lg.max_lines_per_file > 0


def test_load_debate_weights_sum_to_one(temp_config_dir) -> None:
    deb = load_debate()
    total = sum(deb.judge.rubric_weights.values())
    assert 0.99 <= total <= 1.01
    assert deb.pings_per_side >= 1


def test_invalid_weights_rejected(write_config) -> None:
    debate = load_debate().model_dump()
    debate["judge"]["rubric_weights"] = {"a": 0.5, "b": 0.2}  # sum != 1
    write_config("debate.json", debate)
    with pytest.raises(Exception):
        load_debate()


def test_unknown_provider_rejected(write_config) -> None:
    setup = load_setup().model_dump()
    setup["agents"]["pro"]["provider"] = "no-such-provider"
    write_config("setup.json", setup)
    clear_cache()
    with pytest.raises(Exception):
        load_setup()
