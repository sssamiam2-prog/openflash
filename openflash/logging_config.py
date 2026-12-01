"""Centralized logging for OpenFlash."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure root OpenFlash logger with console + rotating file handlers."""
    logger = logging.getLogger("openflash")
    if logger.handlers:
        return logger

    logger.setLevel(level)
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    console.setLevel(level)
    logger.addHandler(console)

    file_handler = RotatingFileHandler(
        LOG_DIR / "openflash.log",
        maxBytes=2_000_000,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)
    file_handler.setLevel(logging.DEBUG)
    logger.addHandler(file_handler)

    # Safety audit trail — always written
    safety = logging.getLogger("openflash.safety")
    safety_handler = RotatingFileHandler(
        LOG_DIR / "safety_audit.log",
        maxBytes=1_000_000,
        backupCount=10,
        encoding="utf-8",
    )
    safety_handler.setFormatter(fmt)
    safety.addHandler(safety_handler)
    safety.setLevel(logging.INFO)
    safety.propagate = True

    logger.info("Logging initialized (level=%s)", logging.getLevelName(level))
    return logger
