"""FIFO logger: bounded number of files, bounded lines per file.

Why not stdlib ``RotatingFileHandler``? It rotates by bytes and keeps a numeric backup,
but our spec says "FIFO logger with configurable file count and lines". This module honours
that literally: when the current file hits ``max_lines_per_file`` we start a fresh file; when
the file count exceeds ``max_files`` we delete the oldest.

The logger is process-safe (each process writes to its own file via the ``process`` field)
and emits JSON lines so logs are machine-parseable.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Iterable
from datetime import UTC, datetime
from logging import Handler, LogRecord
from pathlib import Path
from typing import Any

from debate_arena.shared.config import LoggingConfig, load_logging, repo_root

_lock = threading.Lock()


class FIFOFileHandler(Handler):
    """A handler that writes JSON lines and rotates by line-count, keeping ``max_files``."""

    def __init__(
        self,
        directory: Path,
        filename_prefix: str,
        max_lines_per_file: int,
        max_files: int,
        process_tag: str,
    ) -> None:
        super().__init__()
        self.directory = directory
        self.filename_prefix = filename_prefix
        self.max_lines_per_file = max_lines_per_file
        self.max_files = max_files
        self.process_tag = process_tag
        self._current_file: Path | None = None
        self._current_lines = 0
        self._seq = 0
        self.directory.mkdir(parents=True, exist_ok=True)

    # ----- file rotation ---------------------------------------------------

    def _existing_files(self) -> list[Path]:
        pattern = f"{self.filename_prefix}-{self.process_tag}-*.jsonl"
        return sorted(self.directory.glob(pattern))

    def _evict_old(self) -> None:
        files = self._existing_files()
        while len(files) > self.max_files:
            files[0].unlink(missing_ok=True)
            files = files[1:]

    def _open_new_file(self) -> Path:
        ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        self._seq += 1
        path = (
            self.directory
            / f"{self.filename_prefix}-{self.process_tag}-{ts}-{self._seq:06d}.jsonl"
        )
        path.touch()
        self._current_file = path
        self._current_lines = 0
        self._evict_old()
        return path

    def _ensure_file(self) -> Path:
        if self._current_file is None or self._current_lines >= self.max_lines_per_file:
            return self._open_new_file()
        return self._current_file

    # ----- write ----------------------------------------------------------

    def emit(self, record: LogRecord) -> None:
        try:
            payload: dict[str, Any] = {
                "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
                "level": record.levelname,
                "process": self.process_tag,
                "logger": record.name,
                "message": record.getMessage(),
            }
            extra = getattr(record, "extra_data", None)
            if isinstance(extra, dict):
                payload["extra"] = extra
            if record.exc_info:
                payload["exc_info"] = self.format(record).split("\n", 1)[-1]
            line = json.dumps(payload, ensure_ascii=False)
            with _lock:
                path = self._ensure_file()
                with path.open("a", encoding="utf-8") as f:
                    f.write(line + "\n")
                self._current_lines += 1
        except Exception:  # pragma: no cover
            self.handleError(record)


def get_logger(
    name: str,
    process_tag: str = "main",
    config: LoggingConfig | None = None,
) -> logging.Logger:
    """Return a logger that writes to the FIFO file set for the given ``process_tag``."""
    cfg = config or load_logging()
    logger = logging.getLogger(name)
    logger.setLevel(cfg.level)
    if any(
        isinstance(h, FIFOFileHandler) and h.process_tag == process_tag for h in logger.handlers
    ):
        return logger
    directory = repo_root() / cfg.directory
    handler = FIFOFileHandler(
        directory=directory,
        filename_prefix=cfg.filename_prefix,
        max_lines_per_file=cfg.max_lines_per_file,
        max_files=cfg.max_files,
        process_tag=process_tag,
    )
    handler.setLevel(cfg.level)
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def log_event(
    logger: logging.Logger,
    level: int,
    message: str,
    **extra: Any,
) -> None:
    """Convenience: log with structured extras."""
    logger.log(level, message, extra={"extra_data": extra})


def all_log_lines(process_tag: str | None = None) -> Iterable[dict[str, Any]]:
    """Yield every persisted log line for ``process_tag`` (or all, when ``None``)."""
    cfg = load_logging()
    directory = repo_root() / cfg.directory
    if not directory.is_dir():
        return
    pattern = (
        f"{cfg.filename_prefix}-{process_tag}-*.jsonl"
        if process_tag
        else f"{cfg.filename_prefix}-*.jsonl"
    )
    for path in sorted(directory.glob(pattern)):
        with path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    yield json.loads(line)


def current_process_tag() -> str:
    return os.environ.get("DEBATE_PROCESS_TAG", "main")
