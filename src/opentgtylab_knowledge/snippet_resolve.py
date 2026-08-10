"""Resolve short text snippets from local cached external sources.

Used only to make search/recommend results readable for the model.
Does not score, rank beyond the search backend, or decide next actions.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


def _candidate_roots(repo_root: Path, source_id: str, source_commit: str) -> list[Path]:
    base = repo_root / "data" / "knowledge" / "sources" / source_id
    roots: list[Path] = []
    if source_commit:
        roots.append(base / source_commit)
    if base.is_dir():
        roots.extend(sorted(path for path in base.iterdir() if path.is_dir()))
    return roots


def resolve_snippet(
    repo_root: Path,
    *,
    source_id: str,
    source_commit: str = "",
    source_path: str = "",
    line_start: int | None = None,
    line_end: int | None = None,
    max_chars: int = 1600,
) -> str:
    if not source_id or not source_path:
        return ""
    relative = Path(source_path)
    if relative.is_absolute() or ".." in relative.parts:
        return ""
    for root in _candidate_roots(repo_root, source_id, source_commit):
        target = (root / relative).resolve()
        try:
            target.relative_to(root.resolve())
        except ValueError:
            continue
        if not target.is_file():
            continue
        try:
            text = target.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        lines = text.splitlines()
        if line_start and line_end and 1 <= line_start <= line_end <= len(lines):
            excerpt = "\n".join(lines[line_start - 1 : line_end])
        else:
            excerpt = text
        excerpt = excerpt.strip()
        if len(excerpt) > max_chars:
            excerpt = excerpt[: max_chars - 3].rstrip() + "..."
        return excerpt
    return ""


def attach_snippets(results: list[dict[str, Any]], repo_root: Path, max_chars: int = 1600) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for item in results:
        row = dict(item)
        metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
        snippet = resolve_snippet(
            repo_root,
            source_id=str(row.get("source_id", "")),
            source_commit=str(row.get("source_commit", "")),
            source_path=str(row.get("source_path", "")),
            line_start=metadata.get("line_start") if isinstance(metadata.get("line_start"), int) else None,
            line_end=metadata.get("line_end") if isinstance(metadata.get("line_end"), int) else None,
            max_chars=max_chars,
        )
        if snippet:
            row["snippet"] = snippet
        enriched.append(row)
    return enriched
