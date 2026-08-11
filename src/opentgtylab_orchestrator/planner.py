"""Structured planning boundary around the Pi RPC host."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol

from .contracts import canonical_json, sha256_value
from .hosts.pi import PiHostAdapter, PiRPCError


PLANNER_STATUSES = {"CONTINUE", "DONE", "EXHAUSTED", "BLOCKED"}


@dataclass(frozen=True)
class PlanDecision:
    status: str
    role_group: str = ""
    capability: str = ""
    reason: str = ""
    bounded_input: dict[str, Any] | None = None
    proof_requirement: str = ""

    def __post_init__(self) -> None:
        if self.status not in PLANNER_STATUSES:
            raise ValueError("planner status is invalid")
        if self.status == "CONTINUE" and (not self.role_group or not self.capability):
            raise ValueError("continuing plan requires a role group and capability")

    @property
    def plan_hash(self) -> str:
        return sha256_value({"status": self.status, "role_group": self.role_group, "capability": self.capability, "reason": self.reason, "bounded_input": self.bounded_input or {}, "proof_requirement": self.proof_requirement})


class PlanningHost(Protocol):
    def prompt(self, text: str, request_id: str) -> None: ...
    def events(self, timeout: float = 0.1): ...


class PiCoordinator:
    def __init__(self, host: PlanningHost, system_prompt: str) -> None:
        self.host = host
        self.system_prompt = system_prompt

    def plan(self, context: dict[str, Any], request_id: str) -> PlanDecision:
        if not context.get("knowledge", {}).get("knowledge_completed"):
            raise ValueError("knowledge gate must complete before Pi planning")
        payload = canonical_json({"instruction": self.system_prompt, "context": context, "output": {"status": "CONTINUE|DONE|EXHAUSTED|BLOCKED", "role_group": "string", "capability": "string", "reason": "string", "bounded_input": {}, "proof_requirement": "string"}})
        self.host.prompt(payload, request_id)
        response: dict[str, Any] | None = None
        for event in self.host.events(timeout=1.0):
            value = event.payload
            if value.get("id") not in {None, request_id}:
                continue
            candidate = value.get("result") or value.get("message") or value.get("content")
            if isinstance(candidate, dict):
                response = candidate
            elif isinstance(candidate, str):
                try:
                    parsed = json.loads(candidate)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, dict):
                    response = parsed
        if response is None:
            raise PiRPCError("Pi returned no schema-valid planning decision")
        allowed = set(PlanDecision.__dataclass_fields__)
        unknown = set(response) - allowed
        if unknown:
            raise ValueError(f"unknown Pi plan fields: {', '.join(sorted(unknown))}")
        return PlanDecision(**response)
