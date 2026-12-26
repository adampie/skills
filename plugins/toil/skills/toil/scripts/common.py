"""Time parsing and redaction, shared by the collector and the log.

Standard library only, and Python 3.9 compatible, because that is what macOS
ships and a scheduled run cannot stop to provision an environment.
"""

from __future__ import annotations

import re
from datetime import datetime

REDACTED = "[redacted]"

_SECRET_NAME = (
    r"[\w-]*(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key"
    r"|credential)[\w-]*"
)

_PATTERNS = [
    # Private key blocks, including one cut off by truncation.
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S), REDACTED),
    # Vendor tokens with a recognisable prefix.
    (
        re.compile(
            r"\b(?:sk-[\w-]{16,}|sk_(?:live|test)_\w{10,}|gh[pousr]_\w{20,}|github_pat_\w{20,}"
            r"|glpat-[\w-]{16,}|xox[a-z]-[\w-]{10,}|xapp-[\w-]{10,}|lin_(?:api|oauth)_\w{16,}"
            r"|ntn_\w{16,}|(?:AKIA|ASIA)[A-Z0-9]{16}|AIza[\w-]{30,}|npm_\w{30,}"
            r"|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*)"
        ),
        REDACTED,
    ),
    # Slack incoming webhooks are credentials in URL form.
    (re.compile(r"https://hooks\.slack\.com/\S+"), REDACTED),
    # user:password@host
    (re.compile(r"(\w+://[^\s/:@]*:)[^\s/@]+(@)"), rf"\1{REDACTED}\2"),
    (re.compile(r"(?i)\b(authorization\s*:\s*(?:bearer|basic|token)?\s*)[^\s'\"]+"), rf"\1{REDACTED}"),
    (re.compile(r"(?i)\b(bearer\s+)[\w.~+/=-]{12,}"), rf"\1{REDACTED}"),
    # sshpass -p value, mysql -pvalue
    (re.compile(r"\b(sshpass\s+-p\s*|(?:mysql|mariadb)\w*\s(?:[^|;&]*\s)?-p)(?=\S)[^\s]+"), rf"\1{REDACTED}"),
    # NAME_TOKEN=value, "api_key": "value", --password value
    (
        re.compile(rf"(?i)((?<![\w-]){_SECRET_NAME}[\"']?\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|[^\s\"',;&]+)"),
        rf"\1{REDACTED}",
    ),
    (re.compile(rf"(?i)(--{_SECRET_NAME}\s+)(\"[^\"]*\"|'[^']*'|[^\s-]\S*)"), rf"\1{REDACTED}"),
]

# A long unbroken run mixing cases and digits is a key more often than a word.
# Hex on its own is left alone, because it is usually a commit.
_LONG_RUN = re.compile(r"\b[A-Za-z0-9+_]{32,}={0,2}")


def _long_run(match: re.Match) -> str:
    text = match.group(0)
    mixed = re.search(r"[a-z]", text) and re.search(r"[A-Z]", text) and re.search(r"\d", text)
    return REDACTED if mixed else text


def redact(text: str) -> str:
    """Blank out credentials. A backstop, not a guarantee."""
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return _LONG_RUN.sub(_long_run, text)


def clip(text: str, limit: int) -> str:
    """Redact, flatten to one line, then shorten, so a cut cannot hide a secret."""
    text = " ".join(redact(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def parse_time(value: str) -> datetime:
    """Parse ISO 8601 into an aware datetime. A time with no offset is local."""
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    # fromisoformat takes at most microseconds, and Atuin prints nanoseconds.
    text = re.sub(r"\.(\d+)", lambda m: "." + m.group(1)[:6].ljust(6, "0"), text)
    parsed = datetime.fromisoformat(text)
    return parsed if parsed.tzinfo else parsed.astimezone()
