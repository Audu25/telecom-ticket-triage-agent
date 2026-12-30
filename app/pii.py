"""PII redaction applied before text reaches a model, a log, or storage."""
from __future__ import annotations

import re

_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("URL", re.compile(r"https?://\S+|www\.\S+")),
    ("IP", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    # Card-like or account-like long digit runs (with optional separators).
    ("NUMBER", re.compile(r"\b(?:\d[ -]?){9,}\d\b")),
    # UK-ish phone numbers.
    ("PHONE", re.compile(r"\b(?:\+44|0)(?:\s?\d){9,10}\b")),
    # Full UK postcode (outward code alone is kept: it is routing signal).
    ("POSTCODE", re.compile(r"\b[A-Za-z]{1,2}\d[A-Za-z\d]?\s?\d[A-Za-z]{2}\b")),
]


def redact(text: str) -> tuple[str, bool]:
    """Return (redacted_text, changed)."""
    changed = False
    out = text
    for label, pattern in _PATTERNS:
        out, n = pattern.subn(f"[{label}]", out)
        changed = changed or n > 0
    return out, changed
