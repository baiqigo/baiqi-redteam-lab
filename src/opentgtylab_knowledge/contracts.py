"""Vendor-neutral contracts for derived security knowledge."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

CONTRACT_VERSION = "1.0"


class RecordStatus(str, Enum):
    REFERENCE = "reference"
    OBSERVATION = "observation"
    BLOCKER = "blocker"
    CANDIDATE = "candidate"
    CONFIRMED = "confirmed"
    DIAGNOSTIC = "diagnostic"


class LicenseStatus(str, Enum):
    ALLOWED = "allowed"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"


class BlockerClass(str, Enum):
    WAF = "waf_block"
    CAPTCHA = "captcha"
    RATE_LIMIT = "rate_limited"
    SOFT_BAN = "soft_ban"
    LOGIN_REDIRECT = "login_redirect"
    UNREACHABLE = "unreachable"


@dataclass(frozen=True)
class Diagnostic:
    code: str
    message: str
    severity: str = "warning"
    source_ref: str = ""


@dataclass(frozen=True)
class Provenance:
    source_type: str
    source_ref: str
    source_sha256: str = ""
    case_slug: str = ""
    workflow_id: str = ""
    workflow_revision: int = 0
    event_ids: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class EvidenceRef:
    evidence_id: str
    case_slug: str
    path: str
    sha256: str
    artifact_type: str = "tool-output"
    tool: str = ""
    finding_id: str = ""
    bytes: int = 0
    exists: bool = True


@dataclass(frozen=True)
class KnowledgeRecord:
    record_id: str
    kind: str
    title: str
    content: str
    status: RecordStatus
    provenance: Provenance
    source_path: str = ""
    signals: tuple[str, ...] = ()
    priority: int = 0
    content_sha256: str = ""
    license_status: LicenseStatus = LicenseStatus.UNKNOWN
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class GraphNode:
    node_id: str
    kind: str
    label: str
    properties: dict[str, Any] = field(default_factory=dict)
    evidence_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class GraphEdge:
    edge_id: str
    source: str
    target: str
    kind: str
    properties: dict[str, Any] = field(default_factory=dict)
    evidence_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class AttackNode:
    node_id: str
    kind: str
    label: str
    properties: dict[str, Any] = field(default_factory=dict)
    evidence_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class AttackEdge:
    edge_id: str
    source: str
    target: str
    relation: str
    confidence: float = 1.0
    status: str = "imported"
    properties: dict[str, Any] = field(default_factory=dict)
    evidence_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class AttackGraph:
    nodes: tuple[AttackNode, ...] = ()
    edges: tuple[AttackEdge, ...] = ()


@dataclass(frozen=True)
class AttackPath:
    node_ids: tuple[str, ...]
    edges: tuple[AttackEdge, ...]
    score: float
    missing_prerequisites: tuple[str, ...] = ()
    blockers: tuple[str, ...] = ()


@dataclass(frozen=True)
class QuerySpec:
    operation: str
    query: str = ""
    case_slug: str = ""
    limit: int = 10
    offset: int = 0
    depth: int = 1
    node_id: str = ""
    evidence_id: str = ""


def to_dict(value: Any) -> Any:
    """Convert contract values into stable JSON-compatible values."""
    if isinstance(value, Enum):
        return value.value
    if hasattr(value, "__dataclass_fields__"):
        return {key: to_dict(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): to_dict(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_dict(item) for item in value]
    return value
