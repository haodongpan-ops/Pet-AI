"""
Logging configuration for ecommerce-daily-report.

Provides a rotating file handler (10 MB, 5 backups) and a console handler.
A SanitizingFilter redacts sensitive values — tokens, API keys, webhook URLs —
using regex patterns before any log record reaches a handler.
"""

import logging
import os
import re
from logging.handlers import RotatingFileHandler
from typing import Optional


# ---------------------------------------------------------------------------
# Sensitive-value patterns to redact from log output
# ---------------------------------------------------------------------------
_REDACT_PATTERNS = [
    # Generic bearer / access tokens
    re.compile(r"((?:access[_-]?token|bearer)[=:\s\"']+)[A-Za-z0-9\-_.~+/]+=*", re.IGNORECASE),
    # Shopify PAT  shpat_xxxx
    re.compile(r"(shpat_)[A-Za-z0-9]+", re.IGNORECASE),
    # Generic API key parameter
    re.compile(r"((?:api[_-]?key|apikey)[=:\s\"']+)[A-Za-z0-9\-_.~+/]+=*", re.IGNORECASE),
    # Generic secret
    re.compile(r"((?:client[_-]?secret|secret)[=:\s\"']+)[A-Za-z0-9\-_.~+/]+=*", re.IGNORECASE),
    # DingTalk webhook URLs  (contain the token in the path)
    re.compile(r"(https://oapi\.dingtalk\.com/robot/send\?access_token=)[A-Za-z0-9]+", re.IGNORECASE),
    # Refresh tokens
    re.compile(r"(refresh[_-]?token[=:\s\"']+)[A-Za-z0-9\-_.~+/]+=*", re.IGNORECASE),
    # Fernet / base64-like encrypted blobs prefixed with enc:
    re.compile(r"enc:[A-Za-z0-9+/=]+", re.IGNORECASE),
    # Generic password field
    re.compile(r"(password[=:\s\"']+)\S+", re.IGNORECASE),
]

_REDACT_REPLACEMENT = r"\g<1>[REDACTED]"


def _redact(text: str) -> str:
    """Apply all redaction patterns to *text* and return sanitised string."""
    for pattern in _REDACT_PATTERNS:
        # Patterns that capture a prefix group use backreference group 1;
        # patterns without a capture group replace the whole match.
        try:
            text = pattern.sub(_REDACT_REPLACEMENT, text)
        except re.error:
            # If the pattern has no group 1, fall back to a full replacement
            text = pattern.sub("[REDACTED]", text)
    return text


class SanitizingFilter(logging.Filter):
    """logging.Filter that redacts sensitive data from every log record."""

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        # Sanitize the formatted message string
        record.msg = _redact(str(record.msg))
        # Also sanitize any string args so they don't leak when formatted later
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: _redact(str(v)) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    _redact(str(a)) if isinstance(a, str) else a
                    for a in record.args
                )
        return True


def get_logger(
    name: str = "ecommerce_daily_report",
    log_level: str = "INFO",
    log_dir: Optional[str] = None,
    log_filename: str = "app.log",
    max_bytes: int = 10 * 1024 * 1024,  # 10 MB
    backup_count: int = 5,
) -> logging.Logger:
    """
    Build and return a logger with:
    - A RotatingFileHandler writing to *log_dir*/*log_filename*.
    - A StreamHandler writing to stdout.
    - A SanitizingFilter on both handlers.

    Parameters
    ----------
    name:
        Logger name (used as hierarchy root).
    log_level:
        One of DEBUG / INFO / WARNING / ERROR / CRITICAL.
    log_dir:
        Directory for the log file. Defaults to a ``logs`` subdirectory
        relative to the current working directory.
    log_filename:
        Base name of the rotating log file.
    max_bytes:
        Maximum size in bytes before rotation. Default 10 MB.
    backup_count:
        Number of rotated files to keep. Default 5.

    Returns
    -------
    logging.Logger
    """
    logger = logging.getLogger(name)

    # Avoid adding duplicate handlers if called multiple times
    if logger.handlers:
        return logger

    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    logger.setLevel(numeric_level)

    formatter = logging.Formatter(
        fmt="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    sanitizer = SanitizingFilter()

    # ------------------------------------------------------------------
    # Rotating file handler
    # ------------------------------------------------------------------
    if log_dir is None:
        log_dir = os.path.join(os.getcwd(), "logs")
    os.makedirs(log_dir, exist_ok=True)

    log_path = os.path.join(log_dir, log_filename)
    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(sanitizer)

    # ------------------------------------------------------------------
    # Console handler
    # ------------------------------------------------------------------
    console_handler = logging.StreamHandler()
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(sanitizer)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    # Do not propagate to the root logger to avoid duplicate output
    logger.propagate = False

    return logger
