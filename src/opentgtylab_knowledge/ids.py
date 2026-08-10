"""Deterministic identifiers and serialization."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
from typing import Any

ID_ALGORITHM_VERSION = "sha256-v1"


def canonical_json(value: Any, *, indent: int | None = None) -> str:
    separators = (",", ":") if indent is None else None
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=separators,
        indent=indent,
    )


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def stable_id(prefix: str, value: Any) -> str:
    digest = sha256_bytes(canonical_json(value).encode("utf-8"))
    return f"{prefix}-{digest[:20]}"


def normalize_relative_path(value: str) -> str:
    """Normalize a portable relative path without touching the filesystem."""
    raw = value.replace("\\", "/").strip()
    if not raw or raw.startswith("/") or raw.startswith("//"):
        raise ValueError("path must be a non-empty relative path")
    if len(raw) >= 2 and raw[1] == ":":
        raise ValueError("drive-qualified paths are not allowed")
    path = PurePosixPath(raw)
    if any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("path traversal is not allowed")
    return path.as_posix()


def confined_path(root: Path, relative: str) -> Path:
    root = root.resolve()
    candidate = (root / normalize_relative_path(relative)).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("path escapes its allowed root") from exc
    return candidate
