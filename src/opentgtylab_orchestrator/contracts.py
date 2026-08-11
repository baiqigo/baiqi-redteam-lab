"""Provider-neutral supervisor and worker wire contracts."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

WORKER_CONTRACT_VERSION = "1.0"
WORKER_STATUSES = {"ok", "partial", "blocked", "failed", "cancelled"}
MAX_RESULT_BYTES = 1_000_000
MAX_SUMMARY_LENGTH = 8_000
_SECRET = re.compile(r"(?i)(api[_-]?key|authorization|bearer|cookie|password|secret|token|salt)\s*[:=]")


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_value(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def make_task_key(workflow_id: str, round_number: int, capability: str, task_input: dict[str, Any], scope_snapshot_hash: str) -> str:
    return sha256_value({"workflow_id": workflow_id, "round": round_number, "capability": capability, "input": task_input, "scope_snapshot_hash": scope_snapshot_hash})


class TaskMode(str, Enum):
    AUTOMATED = "automated"
    SEMI_AUTOMATED = "semi_automated"
    MANUAL = "manual"


@dataclass(frozen=True)
class IdentityContext:
    group_id: str = "anonymous"
    session_ref: str = ""
    browser_ref: str = ""
    proxy_ref: str = ""
    evidence_namespace: str = "anonymous"

    def __post_init__(self) -> None:
        if not self.group_id or _SECRET.search(canonical_json(asdict(self))):
            raise ValueError("identity context must contain opaque non-secret references")


@dataclass(frozen=True)
class RevisionAnchor:
    revision_id: str
    digest: str

    def __post_init__(self) -> None:
        if not self.revision_id or len(self.digest) != 64:
            raise ValueError("revision anchor is invalid")


@dataclass(frozen=True)
class WorkerLease:
    lease_id: str
    owner: str
    token_hash: str
    expires_at: str

    def __post_init__(self) -> None:
        if not self.lease_id or not self.owner or len(self.token_hash) != 64 or not self.expires_at:
            raise ValueError("worker lease is invalid")


@dataclass(frozen=True)
class BudgetLimit:
    requests: int = 0
    seconds: int = 0
    bytes: int = 0
    tool_calls: int = 0
    browser_actions: int = 0
    provider_units: int = 0

    def __post_init__(self) -> None:
        if any(value < 0 for value in asdict(self).values()):
            raise ValueError("budget limits cannot be negative")


@dataclass(frozen=True)
class Handoff:
    handoff_id: str
    source_role: str
    destination_role: str
    task_id: str
    capability: str
    map_revision: str
    scope_revision: str
    identity_group: str
    evidence_refs: tuple[str, ...] = ()
    confidence: float = 0.0
    expires_at: str = ""

    def __post_init__(self) -> None:
        if not all((self.handoff_id, self.source_role, self.destination_role, self.task_id, self.capability)):
            raise ValueError("handoff identity is incomplete")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("handoff confidence must be between zero and one")

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["evidence_refs"] = list(self.evidence_refs)
        return value


@dataclass(frozen=True)
class MergeDecision:
    merge_id: str
    accepted_result_hashes: tuple[str, ...]
    quarantined: tuple[dict[str, str], ...] = ()
    created_task_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["accepted_result_hashes"] = list(self.accepted_result_hashes)
        value["quarantined"] = list(self.quarantined)
        value["created_task_ids"] = list(self.created_task_ids)
        return value


@dataclass(frozen=True)
class WorkerTask:
    workflow_id: str
    round: int
    capability: str
    input: dict[str, Any]
    case_revision: int
    case_state_hash: str
    scope_snapshot_hash: str
    required_skills: dict[str, str]
    task_id: str
    task_key: str = ""
    task_mode: str = TaskMode.AUTOMATED.value
    role_group: str = "mapper"
    identity: IdentityContext = field(default_factory=IdentityContext)
    map_revision: str = ""
    scope_revision: str = ""
    lease: WorkerLease | None = None
    budget: BudgetLimit = field(default_factory=BudgetLimit)
    depends_on: tuple[str, ...] = ()
    timeout_seconds: int = 300
    attempt: int = 1
    contract_version: str = WORKER_CONTRACT_VERSION
    message_type: str = "worker.task"

    def __post_init__(self) -> None:
        expected = make_task_key(self.workflow_id, self.round, self.capability, self.input, self.scope_snapshot_hash)
        if self.task_key and self.task_key != expected:
            raise ValueError("worker task key does not match its canonical input")
        object.__setattr__(self, "task_key", expected)
        if self.task_mode not in {item.value for item in TaskMode}:
            raise ValueError("worker task mode is invalid")
        if not self.role_group:
            raise ValueError("worker task role group is required")
        if self.contract_version != WORKER_CONTRACT_VERSION or self.message_type != "worker.task":
            raise ValueError("unsupported worker task contract")
        if self.round < 1 or self.case_revision < 0 or self.attempt < 1 or self.timeout_seconds < 1:
            raise ValueError("worker task bounds are invalid")
        for digest in (self.case_state_hash, self.scope_snapshot_hash, *self.required_skills.values()):
            if len(digest) != 64:
                raise ValueError("worker task anchors must be SHA-256 values")

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["depends_on"] = list(self.depends_on)
        return value


@dataclass(frozen=True)
class WorkerProgress:
    run_id: str
    task_id: str
    task_key: str
    phase: str
    message: str
    metrics: dict[str, Any] = field(default_factory=dict)
    contract_version: str = WORKER_CONTRACT_VERSION
    message_type: str = "worker.progress"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class WorkerResult:
    run_id: str
    task_id: str
    task_key: str
    worker_id: str
    case_revision: int
    case_state_hash: str
    scope_snapshot_hash: str
    skill_digests: dict[str, str]
    status: str
    summary: str
    identity_group: str = "anonymous"
    map_revision: str = ""
    scope_revision: str = ""
    lease_id: str = ""
    budget_used: BudgetLimit = field(default_factory=BudgetLimit)
    handoffs: tuple[Handoff, ...] = ()
    observations: tuple[dict[str, Any], ...] = ()
    hypotheses: tuple[dict[str, Any], ...] = ()
    evidence: tuple[dict[str, Any], ...] = ()
    artifacts: tuple[dict[str, Any], ...] = ()
    graph_updates: tuple[dict[str, Any], ...] = ()
    suggested_tasks: tuple[dict[str, Any], ...] = ()
    metrics: dict[str, Any] = field(default_factory=dict)
    errors: tuple[dict[str, Any], ...] = ()
    started_at: str = ""
    finished_at: str = ""
    contract_version: str = WORKER_CONTRACT_VERSION
    message_type: str = "worker.result"

    def __post_init__(self) -> None:
        if self.status not in WORKER_STATUSES:
            raise ValueError("worker result status is invalid")
        if self.contract_version != WORKER_CONTRACT_VERSION or self.message_type != "worker.result":
            raise ValueError("unsupported worker result contract")
        for digest in (self.case_state_hash, self.scope_snapshot_hash, *self.skill_digests.values()):
            if len(digest) != 64:
                raise ValueError("worker result anchors must be SHA-256 values")

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        for key in ("handoffs", "observations", "hypotheses", "evidence", "artifacts", "graph_updates", "suggested_tasks", "errors"):
            value[key] = list(value[key])
        return value

    @property
    def result_hash(self) -> str:
        return sha256_value(self.to_dict())

    def validate_against(self, task: WorkerTask, *, case_root: Path | None = None) -> None:
        mismatches = []
        for name in ("task_id", "task_key", "case_revision", "case_state_hash", "scope_snapshot_hash"):
            if getattr(self, name) != getattr(task, name):
                mismatches.append(name)
        if self.skill_digests != task.required_skills:
            mismatches.append("skill_digests")
        if self.identity_group != task.identity.group_id:
            mismatches.append("identity_group")
        if self.map_revision != task.map_revision:
            mismatches.append("map_revision")
        if self.scope_revision != task.scope_revision:
            mismatches.append("scope_revision")
        if task.lease is not None and self.lease_id != task.lease.lease_id:
            mismatches.append("lease_id")
        if self.worker_id.strip() == "":
            mismatches.append("worker_id")
        if len(self.summary) > MAX_SUMMARY_LENGTH or _SECRET.search(self.summary):
            mismatches.append("summary_redaction")
        if len(canonical_json(self.to_dict()).encode("utf-8")) > MAX_RESULT_BYTES:
            mismatches.append("result_size")
        for artifact in self.artifacts:
            if not isinstance(artifact, dict) or not artifact.get("artifact_id") or not artifact.get("sha256"):
                mismatches.append("artifact_schema")
                continue
            if case_root is not None and artifact.get("path"):
                path = (case_root / str(artifact["path"])).resolve()
                try:
                    path.relative_to(case_root.resolve())
                except ValueError:
                    mismatches.append("artifact_path")
        for item in (*self.observations, *self.hypotheses, *self.evidence, *self.graph_updates, *self.suggested_tasks, *self.errors):
            if not isinstance(item, dict) or _SECRET.search(canonical_json(item)):
                mismatches.append("redaction")
                break
        if mismatches:
            raise ValueError(f"worker result anchors or schema mismatch: {', '.join(dict.fromkeys(mismatches))}")
