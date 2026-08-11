"""Persisted worker lease construction and expiry checks."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .contracts import WorkerLease, sha256_value


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def issue_lease(task_id: str, owner: str, ttl_seconds: int, nonce: str) -> WorkerLease:
    if ttl_seconds < 1:
        raise ValueError("lease TTL must be positive")
    lease_id = "lease-" + sha256_value({"task_id": task_id, "owner": owner, "nonce": nonce})[:16]
    token_hash = sha256_value({"lease_id": lease_id, "nonce": nonce})
    expires_at = (utc_now() + timedelta(seconds=ttl_seconds)).isoformat()
    return WorkerLease(lease_id, owner, token_hash, expires_at)


def lease_expired(lease: WorkerLease, at: datetime | None = None) -> bool:
    expiry = datetime.fromisoformat(lease.expires_at.replace("Z", "+00:00"))
    return expiry <= (at or utc_now())


def validate_lease(lease: WorkerLease, *, owner: str, token_hash: str, at: datetime | None = None) -> None:
    if lease.owner != owner or lease.token_hash != token_hash:
        raise ValueError("lease ownership mismatch")
    if lease_expired(lease, at):
        raise ValueError("lease expired")
