"""Plain local logging setup.

Log files live inside the local data folder. This module sets a format and rotation
only. It never logs settings tokens, API keys, or request bodies. A full redaction
filter belongs to a later phase.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
MAX_BYTES = 1_000_000
BACKUP_COUNT = 3


def setup_logging(data_dir: Path, level: int = logging.INFO) -> Path:
    """Attach one rotating file handler under ``data_dir/logs``. Returns the log path."""
    log_dir = Path(data_dir) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "financer.log"
    root = logging.getLogger("financer")
    root.setLevel(level)
    already = any(
        isinstance(handler, RotatingFileHandler) and Path(handler.baseFilename) == log_path.resolve()
        for handler in root.handlers
    )
    if not already:
        handler = RotatingFileHandler(log_path, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8")
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        root.addHandler(handler)
    return log_path
