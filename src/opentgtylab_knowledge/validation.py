"""Fail-closed validation for derived knowledge."""
from __future__ import annotations

import re
from typing import Any

from .contracts import BlockerClass, KnowledgeRecord, RecordStatus
from .ids import normalize_relative_path

MAX_RECORD_BYTES = 256_000
MAX_QUERY_LENGTH = 4_096
MAX_RESULTS = 100
MAX_GRAPH_DEPTH = 3
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
SECRET_KEY_RE = re.compile(
    r"(?:authorization|set-cookie|cookie|password|passwd|secret|api[_-]?key|access[_-]?token|refresh[_-]?token|private[_-]?key)",
    re.IGNORECASE,
)
SECRET_VALUE_RE = re.compile(
    r"(?:bearer\s+[A-Za-z0-9._~+/=-]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})",
    re.IGNORECASE,
)
INLINE_SECRET_RE = re.compile(
    r"(?:api[_-]?key|password|passwd|secret|access[_-]?token|refresh[_-]?token)\s*[:=]\s*[^\s\"']{3,}",
    re.IGNORECASE,
)
BLOCKER_TERMS = {
    item.value for item in BlockerClass
} | {"waf", "captcha", "rate_limit", "429", "soft_ban", "login_redirect", "unreachable"}


def contains_secret(value: Any, *, key: str = "") -> bool:
    if key and SECRET_KEY_RE.search(key):
        return bool(value)
    if isinstance(value, str):
        return bool(SECRET_VALUE_RE.search(value) or INLINE_SECRET_RE.search(value))
    if isinstance(value, dict):
        return any(contains_secret(item, key=str(name)) for name, item in value.items())
    if isinstance(value, (list, tuple)):
        return any(contains_secret(item) for item in value)
    return False


def redact_mapping(value: Any) -> Any:
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            result[str(key)] = "<REDACTED>" if SECRET_KEY_RE.search(str(key)) and item else redact_mapping(item)
        return result
    if isinstance(value, list):
        return [redact_mapping(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_mapping(item) for item in value)
    if isinstance(value, str):
        value = SECRET_VALUE_RE.sub("<REDACTED_SECRET>", value)
        return INLINE_SECRET_RE.sub("<REDACTED_INLINE_SECRET>", value)
    return value


def validate_sha256(value: str, *, required: bool = True) -> None:
    if not value and not required:
        return
    if not SHA256_RE.fullmatch(value):
        raise ValueError("invalid SHA-256 digest")


def classify_status(value: Any) -> RecordStatus:
    text = str(value or "").lower().replace("-", "_")
    if any(term in text for term in BLOCKER_TERMS):
        return RecordStatus.BLOCKER
    if text in {"confirmed", "verified", "proven"}:
        return RecordStatus.CONFIRMED
    if text in {"candidate", "lead", "likely", "quarantined"}:
        return RecordStatus.CANDIDATE
    return RecordStatus.OBSERVATION


def validate_record(record: KnowledgeRecord) -> None:
    if not record.record_id or not record.kind or not record.title:
        raise ValueError("record identity, kind, and title are required")
    if len(record.content.encode("utf-8")) > MAX_RECORD_BYTES:
        raise ValueError("record exceeds maximum size")
    if record.source_path:
        normalize_relative_path(record.source_path)
    if contains_secret(record.content) or contains_secret(record.metadata):
        raise ValueError("record contains secret-like material")
    if record.status is RecordStatus.CONFIRMED and any(
        term in record.content.lower() for term in BLOCKER_TERMS
    ):
        raise ValueError("blocker observations cannot be confirmed findings")
