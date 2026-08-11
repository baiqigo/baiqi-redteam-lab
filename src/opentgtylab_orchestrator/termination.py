"""Proof-backed terminal state evaluation."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TerminationDecision:
    status: str
    satisfied: tuple[str, ...]
    missing: tuple[str, ...]
    reason: str


def evaluate_termination(state: dict[str, Any], *, executable_tasks: int, round_number: int, max_rounds: int) -> TerminationDecision:
    objective = state.get("objective", {})
    conditions = objective.get("success_conditions", []) if isinstance(objective, dict) else []
    board = state.get("blackboard", {})
    evidence = board.get("evidence", [])
    satisfied = set()
    for item in evidence:
        if not isinstance(item, dict) or not item.get("evidence_id"):
            continue
        if item.get("reproducibility") not in {"reproduced", "fixture"}:
            continue
        satisfied.update(str(value) for value in item.get("supports", []))
    required = {str(item.get("id", item)) if isinstance(item, dict) else str(item) for item in conditions}
    met = tuple(sorted(required & satisfied))
    missing = tuple(sorted(required - satisfied))
    if required and not missing:
        return TerminationDecision("DONE", met, (), "all success conditions have evidence")
    if executable_tasks == 0:
        reason = "round budget exhausted with no executable task" if round_number >= max_rounds else "no executable task remains"
        return TerminationDecision("EXHAUSTED", met, missing, reason)
    return TerminationDecision("CONTINUE", met, missing, "proof is incomplete")
