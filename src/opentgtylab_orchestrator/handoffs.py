"""Typed role-to-role handoff validation."""
from __future__ import annotations

from datetime import datetime, timezone

from .contracts import Handoff, WorkerTask


def validate_handoff(handoff: Handoff, task: WorkerTask, *, destination_capabilities: set[str]) -> None:
    if handoff.task_id != task.task_id:
        raise ValueError("handoff task mismatch")
    if handoff.map_revision != task.map_revision or handoff.scope_revision != task.scope_revision:
        raise ValueError("handoff revision mismatch")
    if handoff.identity_group != task.identity.group_id:
        raise ValueError("handoff identity mismatch")
    if handoff.capability not in destination_capabilities:
        raise ValueError("handoff capability is unavailable to destination role")
    if handoff.expires_at:
        expiry = datetime.fromisoformat(handoff.expires_at.replace("Z", "+00:00"))
        if expiry <= datetime.now(timezone.utc):
            raise ValueError("handoff expired")
