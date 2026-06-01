from __future__ import annotations

import logging

from debate_arena.shared.logger import (
    all_log_lines,
    current_process_tag,
    get_logger,
    log_event,
)


def test_logger_writes_and_rotates(temp_config_dir, write_config) -> None:
    write_config(
        "logging_config.json",
        {
            "level": "INFO",
            "directory": "logs",
            "max_lines_per_file": 3,
            "max_files": 2,
            "filename_prefix": "debate",
        },
    )
    logger = get_logger("test.rotation", process_tag="rot")
    for i in range(15):
        log_event(logger, logging.INFO, "msg", i=i)

    lines = list(all_log_lines("rot"))
    # Bounded by max_files * max_lines = 2 * 3 = 6
    assert len(lines) <= 6
    assert all(line["process"] == "rot" for line in lines)
    assert lines[-1]["extra"]["i"] == 14


def test_idempotent_handler_attach(temp_config_dir) -> None:
    a = get_logger("idem", process_tag="x")
    before = len(a.handlers)
    b = get_logger("idem", process_tag="x")
    assert a is b
    assert len(b.handlers) == before


def test_current_process_tag_default(monkeypatch) -> None:
    monkeypatch.delenv("DEBATE_PROCESS_TAG", raising=False)
    assert current_process_tag() == "main"
    monkeypatch.setenv("DEBATE_PROCESS_TAG", "father")
    assert current_process_tag() == "father"
