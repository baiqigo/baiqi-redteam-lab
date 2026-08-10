"""External knowledge source registry and machine-readable source contracts."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .ids import canonical_json, sha256_bytes


@dataclass(frozen=True)
class SourceSpec:
    source_id: str
    kind: str
    repository: str
    ref: str
    license: str
    mode: str
    parser: str
    include: tuple[str, ...]
    categories: tuple[str, ...]
    max_files: int
    max_bytes: int


@dataclass(frozen=True)
class CachedSource:
    spec: SourceSpec
    commit: str
    root: Path
    tree_sha256: str
    files: tuple[Path, ...]


def load_registry(path: Path) -> tuple[SourceSpec, ...]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("schema_version") != "1.0":
        raise ValueError("unsupported knowledge source registry version")
    sources = []
    for item in raw.get("sources", []):
        if not isinstance(item, dict):
            raise ValueError("source registry entries must be objects")
        required = ("source_id", "kind", "repository", "ref", "license", "mode", "parser")
        if any(not item.get(key) for key in required):
            raise ValueError("source registry entry is missing a required field")
        source = SourceSpec(
            source_id=str(item["source_id"]), kind=str(item["kind"]),
            repository=str(item["repository"]), ref=str(item["ref"]),
            license=str(item["license"]), mode=str(item["mode"]),
            parser=str(item["parser"]), include=tuple(str(value) for value in item.get("include", [])),
            categories=tuple(sorted({str(value) for value in item.get("categories", [])})),
            max_files=int(item.get("max_files", 0)), max_bytes=int(item.get("max_bytes", 0)),
        )
        if source.mode not in {"full_text", "structured", "metadata_only"}:
            raise ValueError(f"unsupported source mode: {source.mode}")
        sources.append(source)
    return tuple(sorted(sources, key=lambda item: item.source_id))


def source_set_digest(sources: tuple[SourceSpec, ...]) -> str:
    data = [{
        "source_id": item.source_id, "repository": item.repository, "ref": item.ref,
        "license": item.license, "mode": item.mode, "parser": item.parser,
        "include": item.include, "categories": item.categories,
    } for item in sources]
    return sha256_bytes(canonical_json(data).encode("utf-8"))
