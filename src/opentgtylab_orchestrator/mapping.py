"""Canonical asset-map revisions and coverage accounting."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from .contracts import sha256_value


COVERAGE_DIMENSIONS = ("dns", "services", "http", "routes", "api", "identity", "business")


def canonical_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("asset URL must use http or https and include a host")
    host = parsed.hostname.encode("idna").decode("ascii").lower()
    default_port = (parsed.scheme == "http" and parsed.port == 80) or (parsed.scheme == "https" and parsed.port == 443)
    netloc = host if parsed.port is None or default_port else f"{host}:{parsed.port}"
    path = parsed.path or "/"
    query_names = sorted({key for key, _ in parse_qsl(parsed.query, keep_blank_values=True)})
    query = "&".join(f"{key}=" for key in query_names)
    return urlunsplit((parsed.scheme.lower(), netloc, path, query, ""))


@dataclass(frozen=True)
class AssetObservation:
    source: str
    kind: str
    value: str
    identity_group: str = "anonymous"
    confidence: float = 1.0
    evidence_refs: tuple[str, ...] = ()

    @property
    def observation_id(self) -> str:
        return "obs-" + sha256_value({"source": self.source, "kind": self.kind, "value": self.value, "identity_group": self.identity_group})[:16]

    def to_dict(self) -> dict[str, Any]:
        return {"observation_id": self.observation_id, "source": self.source, "kind": self.kind, "value": self.value, "identity_group": self.identity_group, "confidence": self.confidence, "evidence_refs": list(self.evidence_refs)}


class AssetMap:
    def __init__(self, case_id: str, scope_revision: str, state: dict[str, Any] | None = None) -> None:
        current = state or {}
        self.case_id = case_id
        self.scope_revision = scope_revision
        self.assets: dict[str, dict[str, Any]] = {str(item["asset_id"]): dict(item) for item in current.get("assets", []) if isinstance(item, dict) and item.get("asset_id")}
        self.observations: dict[str, dict[str, Any]] = {str(item["observation_id"]): dict(item) for item in current.get("observations", []) if isinstance(item, dict) and item.get("observation_id")}
        self.coverage = {key: int(current.get("coverage", {}).get(key, 0)) for key in COVERAGE_DIMENSIONS}
        self.status = str(current.get("status", "open"))

    def add_url(self, url: str, source: str, *, in_scope: bool, identity_group: str = "anonymous") -> str:
        canonical = canonical_url(url)
        asset_id = "asset-" + sha256_value({"case_id": self.case_id, "url": canonical})[:16]
        self.assets[asset_id] = {"asset_id": asset_id, "kind": "url", "value": canonical, "source": source, "in_scope": bool(in_scope), "identity_group": identity_group}
        return asset_id

    def ingest(self, observations: list[AssetObservation]) -> None:
        if self.status == "frozen":
            raise ValueError("frozen asset map must be revised before ingestion")
        for observation in observations:
            if not 0.0 <= observation.confidence <= 1.0:
                raise ValueError("observation confidence must be between zero and one")
            self.observations[observation.observation_id] = observation.to_dict()

    def set_coverage(self, dimension: str, percent: int) -> None:
        if dimension not in COVERAGE_DIMENSIONS or not 0 <= percent <= 100:
            raise ValueError("coverage value is invalid")
        self.coverage[dimension] = percent

    def snapshot(self, *, freeze: bool = False) -> dict[str, Any]:
        status = "frozen" if freeze else self.status
        body = {"case_id": self.case_id, "scope_revision": self.scope_revision, "status": status, "assets": [self.assets[key] for key in sorted(self.assets)], "observations": [self.observations[key] for key in sorted(self.observations)], "coverage": dict(sorted(self.coverage.items()))}
        body["revision"] = "map-" + sha256_value(body)[:16]
        if freeze:
            self.status = "frozen"
        return body
