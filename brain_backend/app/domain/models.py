from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit
import re


class StatusProvenance(StrEnum):
    NATIVE_RUNTIME = "native_runtime"
    EVENT_DERIVED = "event_derived"
    EXTERNAL_UNAVAILABLE = "external_unavailable"
    STALE = "stale"
    UNKNOWN = "unknown"


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    UNAVAILABLE = "unavailable"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    if not slug:
        raise ValueError("case name must contain letters or digits")
    return slug[:80]


def normalize_target(url: str) -> str:
    parsed = urlsplit(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("target URL must use http or https and include a host")
    if parsed.username or parsed.password:
        raise ValueError("target URL must not embed credentials")
    hostname = parsed.hostname.lower()
    netloc = hostname if parsed.port is None else f"{hostname}:{parsed.port}"
    path = parsed.path.rstrip("/") or "/"
    return urlunsplit((parsed.scheme.lower(), netloc, path, parsed.query, ""))


@dataclass(frozen=True)
class Capability:
    id: str
    label: str
    status: str
    detail: str = ""
    provenance: StatusProvenance = StatusProvenance.UNKNOWN


@dataclass
class RunRecord:
    run_id: str
    case_id: str
    adapter: str
    status: RunStatus
    provenance: StatusProvenance
    created_at: str = field(default_factory=utc_now)
    started_at: str | None = None
    ended_at: str | None = None
    heartbeat_at: str | None = None
    pid: int | None = None
    return_code: int | None = None
    message: str = ""
    worker_id: str = "master"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["status"] = self.status.value
        result["provenance"] = self.provenance.value
        return result


@dataclass(frozen=True)
class GraphNode:
    id: str
    label: str
    kind: str
    status: str | None = None
    provenance: str | None = None
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class GraphEdge:
    id: str
    source: str
    target: str
    label: str
    confidence: float | None = None
    provenance: str = "case_evidence"


def case_path(cases_root: Path, case_id: str) -> Path:
    normalized = safe_slug(case_id)
    candidate = (cases_root / normalized).resolve()
    root = cases_root.resolve()
    if root not in candidate.parents and candidate != root:
        raise ValueError("invalid case path")
    return candidate
