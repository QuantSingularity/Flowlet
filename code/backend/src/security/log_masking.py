"""Redact personal data and secrets from log records before they are written."""

import logging
import re

_PATTERNS = (
    (re.compile(r"(?i)\b(Bearer)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 [REDACTED]"),
    (re.compile(r"\bfl_(live|test)_[A-Za-z0-9]{6,}"), r"fl_\1_[REDACTED]"),
    (re.compile(r"\bwhsec_[A-Za-z0-9]{6,}"), "whsec_[REDACTED]"),
    (
        re.compile(
            r"(?i)\b(password|secret|token|api_key)(['\"]?\s*[:=]\s*['\"]?)[^\s'\",}]+"
        ),
        r"\1\2[REDACTED]",
    ),
    (
        re.compile(
            r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b"
        ),
        r"\1***@\2",
    ),
    (
        re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,4})?\b"),
        "[IBAN REDACTED]",
    ),
    (re.compile(r"\b(?:\d[ -]?){12,15}(\d{4})\b"), r"[CARD ****\1]"),
)


def mask(text: str) -> str:
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


class MaskingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        masked = mask(message)
        if masked != message:
            record.msg, record.args = masked, None
        return True


def install(logger: logging.Logger = None) -> None:
    """Attach the filter to every handler of the root logger (and the given logger)."""
    targets = [logging.getLogger()] + ([logger] if logger else [])
    for lg in targets:
        for handler in lg.handlers:
            if not any(isinstance(f, MaskingFilter) for f in handler.filters):
                handler.addFilter(MaskingFilter())
