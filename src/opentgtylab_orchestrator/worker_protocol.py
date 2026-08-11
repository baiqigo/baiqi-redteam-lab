"""Parse the worker JSONL protocol with one terminal result."""
from __future__ import annotations

import json
from dataclasses import fields
from typing import Iterable

from .contracts import BudgetLimit, Handoff, WorkerProgress, WorkerResult


def _construct(cls, value: dict):
    allowed = {item.name for item in fields(cls)}
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"unknown {cls.__name__} fields: {', '.join(sorted(unknown))}")
    tuple_fields = {"handoffs", "observations", "hypotheses", "evidence", "artifacts", "graph_updates", "suggested_tasks", "errors"}
    for name in tuple_fields & set(value):
        if name == "handoffs":
            value[name] = tuple(Handoff(**item) if isinstance(item, dict) else item for item in value[name])
        else:
            value[name] = tuple(value[name])
    if cls is WorkerResult and isinstance(value.get("budget_used"), dict):
        value["budget_used"] = BudgetLimit(**value["budget_used"])
    return cls(**value)


def parse_worker_jsonl(lines: Iterable[str]) -> tuple[list[WorkerProgress], WorkerResult]:
    progress: list[WorkerProgress] = []
    terminal: WorkerResult | None = None
    for line_number, raw in enumerate(lines, 1):
        if not raw.strip():
            continue
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"worker protocol line {line_number} is not valid JSON") from exc
        if not isinstance(value, dict):
            raise ValueError(f"worker protocol line {line_number} must be an object")
        message_type = value.get("message_type")
        if message_type == "worker.progress":
            if terminal is not None:
                raise ValueError("worker progress cannot follow the terminal result")
            progress.append(_construct(WorkerProgress, value))
        elif message_type == "worker.result":
            if terminal is not None:
                raise ValueError("worker emitted more than one terminal result")
            terminal = _construct(WorkerResult, value)
        else:
            raise ValueError(f"unknown worker message type on line {line_number}")
    if terminal is None:
        raise ValueError("worker emitted no terminal result")
    return progress, terminal


def encode_message(message: WorkerProgress | WorkerResult) -> str:
    return json.dumps(message.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
