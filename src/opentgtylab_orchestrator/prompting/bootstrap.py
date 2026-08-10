"""Canonical session bootstrap contracts and state anchoring."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any

BOOTSTRAP_VERSION = "1.0"


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def session_state_hash(state: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(state).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SessionBootstrap:
    session_epoch: int
    case_id: str
    case_revision: int
    case_state_hash: str
    lab_context: dict[str, Any]
    objective: dict[str, Any]
    scope: dict[str, Any]
    worker_policy: dict[str, Any]
    evidence_policy: dict[str, Any]
    required_skill_ids: tuple[str, ...] = ()
    required_skill_digests: dict[str, str] = field(default_factory=dict)
    current_plan_ref: str = ""
    assigned_task: dict[str, Any] = field(default_factory=dict)
    contract_version: str = BOOTSTRAP_VERSION

    def __post_init__(self) -> None:
        if self.contract_version != BOOTSTRAP_VERSION:
            raise ValueError("unsupported bootstrap contract version")
        if self.session_epoch < 1 or self.case_revision < 0:
            raise ValueError("invalid session epoch or case revision")
        if not self.case_id or len(self.case_state_hash) != 64:
            raise ValueError("case ID and SHA-256 state hash are required")
        if self.lab_context.get("type") not in {"ctf", "lab", "training"}:
            raise ValueError("lab context type is invalid")
        if not self.lab_context.get("scope_ref"):
            raise ValueError("lab context scope reference is required")
        if len(set(self.required_skill_ids)) != len(self.required_skill_ids):
            raise ValueError("required skill IDs must be unique")
        for skill_id, digest in self.required_skill_digests.items():
            if skill_id not in self.required_skill_ids or len(digest) != 64:
                raise ValueError("skill digest does not match a required skill")

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["required_skill_ids"] = list(self.required_skill_ids)
        return value

    def canonical(self) -> str:
        return canonical_json(self.to_dict())

    def validate_state(self, state: dict[str, Any], revision: int) -> None:
        if revision != self.case_revision:
            raise ValueError("session bootstrap case revision is stale")
        if session_state_hash(state) != self.case_state_hash:
            raise ValueError("session bootstrap state hash does not match")
