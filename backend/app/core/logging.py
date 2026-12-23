"""Structured logging configuration for the QwikEats backend."""

import logging

import structlog

from app.core.config import get_settings


def configure_logging() -> None:
    """Configure structlog-based structured logging.

    The log level is taken from the ``LOG_LEVEL`` setting (default INFO).
    Request logging (with correlation ids) is set up in ``app.main``.
    """
    settings = get_settings()
    level_name = settings.log_level.upper()
    level = getattr(logging, level_name, logging.INFO)

    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.format_exc_info,
            structlog.dev.ConsoleRenderer(),
        ],
    )
    structlog.get_logger(__name__).debug(
        "structured logging configured (level=%s)", settings.log_level
    )
