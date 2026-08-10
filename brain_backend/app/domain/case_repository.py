from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.misc.workflow_state import WorkflowStore, validate_events

from .models import GraphEdge, GraphNode, case_path, normalize_target, safe_slug


class CaseRepository:
    """Dashboard-facing adapter over the canonical hash-chained WorkflowStore."""

    def __init__(self, repo_root: Path):
        self.repo_root = repo_root.resolve()
        self.cases_root = self.repo_root / "cases"

    def create(
        self,
        *,
        target_url: str,
        name: str | None,
        scope: list[str] | None,
        policy_mode: str,
        lane: str = "web",
        objective: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        target = normalize_target(target_url)
        case_id = safe_slug(name or target.split("//", 1)[-1])
        directory = case_path(self.cases_root, case_id)
        store = WorkflowStore(directory)
        state = store.create(
            case_id,
            f"Analyze {target}",
            scope or [target],
            lane=lane,
            mode=policy_mode,
        )
        store.append(
            "brain.case.configured",
            {
                "brain_version": "1.0",
                "target_url": target,
                "scope": scope or [target],
                "policy_mode": policy_mode,
            },
            actor="brain-api",
        )
        if objective is not None:
            store.append("objective.updated", {"objective": objective}, actor="brain-api")
        return self.snapshot(case_id)

    def list_cases(self) -> list[dict[str, Any]]:
        if not self.cases_root.exists():
            return []
        cases = []
        for directory in sorted(self.cases_root.iterdir()):
            if not directory.is_dir() or not (directory / "workflow.events.jsonl").exists():
                continue
            try:
                cases.append(self.snapshot(directory.name))
            except (OSError, ValueError, json.JSONDecodeError):
                continue
        return cases

    def case_directory(self, case_id: str) -> Path:
        return case_path(self.cases_root, case_id)

    def snapshot(self, case_id: str) -> dict[str, Any]:
        directory = case_path(self.cases_root, case_id)
        state = WorkflowStore(directory).load()
        return {
            "case_id": state["slug"],
            "workflow_id": state["workflow_id"],
            "state": state,
            "revision": len(validate_events(directory / "workflow.events.jsonl")),
        }

    def events_after(self, case_id: str, revision: int = 0) -> list[dict[str, Any]]:
        directory = case_path(self.cases_root, case_id)
        return [
            event
            for event in validate_events(directory / "workflow.events.jsonl")
            if event["revision"] > revision
        ]

    def append(
        self,
        case_id: str,
        event_type: str,
        payload: dict[str, Any],
        *,
        actor: str = "brain-api",
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        directory = case_path(self.cases_root, case_id)
        event, _ = WorkflowStore(directory).append(
            event_type,
            payload,
            actor=actor,
            expected_revision=expected_revision,
        )
        return event

    def knowledge_graph(self, case_id: str) -> dict[str, Any]:
        snapshot = self.snapshot(case_id)
        state = snapshot["state"]
        nodes: list[GraphNode] = [
            GraphNode(
                id=f"case:{case_id}",
                label=case_id,
                kind="case",
                data={"target": state["scope"]["targets"]},
            )
        ]
        edges: list[GraphEdge] = []
        groups = (
            ("assets", "asset"),
            ("signals", "signal"),
            ("hypotheses", "hypothesis"),
            ("evidence", "evidence"),
            ("findings", "finding"),
            ("blockers", "blocker"),
        )
        for key, kind in groups:
            for index, item in enumerate(state.get(key, [])):
                item_data = item if isinstance(item, dict) else {"value": str(item)}
                item_id = str(item_data.get("id") or f"{kind}:{index}")
                node_id = f"{kind}:{item_id}"
                nodes.append(
                    GraphNode(
                        id=node_id,
                        label=str(item_data.get("title") or item_data.get("claim") or item_data.get("value") or item_id),
                        kind=kind,
                        status=str(item_data.get("status", "")) or None,
                        data=item_data,
                    )
                )
                edges.append(
                    GraphEdge(
                        id=f"case-{node_id}",
                        source=f"case:{case_id}",
                        target=node_id,
                        label=f"has {kind}",
                    )
                )
        return {
            "case_id": case_id,
            "nodes": [node.__dict__ for node in nodes],
            "edges": [edge.__dict__ for edge in edges],
        }
