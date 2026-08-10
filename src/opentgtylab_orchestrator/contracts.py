"""Provider-neutral supervisor and worker wire contracts."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any

WORKER_CONTRACT_VERSION = "1.0"
WORKER_STATUSES = {"ok", "partial", "blocked", "failed", "cancelled"}


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_value(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def make_task_key(workflow_id: str, round_number: int, capability: str, task_input: dict[str, Any], scope_snapshot_hash: str) -> str:
    return sha256_value({"workflow_id": workflow_id, "round": round_number, "capability": capability, "input": task_input, "scope_snapshot_hash": scope_snapshot_hash})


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
        for key in ("observations", "hypotheses", "evidence", "artifacts", "graph_updates", "suggested_tasks", "errors"):
            value[key] = list(value[key])
        return value

    @property
    def result_hash(self) -> str:
        return sha256_value(self.to_dict())

    def validate_against(self, task: WorkerTask) -> None:
        mismatches = []
        for name in ("task_id", "task_key", "case_revision", "case_state_hash", "scope_snapshot_hash"):
            if getattr(self, name) != getattr(task, name):
                mismatches.append(name)
        if self.skill_digests != task.required_skills:
            mismatches.append("skill_digests")
        if mismatches:
            raise ValueError(f"worker result anchors mismatch: {', '.join(mismatches)}")
