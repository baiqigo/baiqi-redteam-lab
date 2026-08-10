"""Pinned GitHub source acquisition into a derived knowledge cache."""
from __future__ import annotations

import fnmatch
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath
from typing import Any

from .ids import canonical_json, sha256_bytes
from .sources import CachedSource, SourceSpec

GITHUB_API = "https://api.github.com"
TEXT_SUFFIXES = {".md", ".markdown", ".yaml", ".yml", ".json", ".py", ".html", ".htm"}


class GitHubSourceError(RuntimeError):
    pass


def _github_headers() -> dict[str, str]:
    import os

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "OpenTgtyLab-Knowledge",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if token.strip():
        headers["Authorization"] = f"Bearer {token.strip()}"
    return headers


def _request(url: str) -> Any:
    request = urllib.request.Request(url, headers=_github_headers())
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise GitHubSourceError(f"GitHub API returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise GitHubSourceError("GitHub source request failed") from exc


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Compile a glob that understands ** across path segments."""
    parts: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            parts.append(r"(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            parts.append(r".*")
            i += 2
        elif pattern[i] == "*":
            parts.append(r"[^/]*")
            i += 1
        elif pattern[i] == "?":
            parts.append(r"[^/]")
            i += 1
        else:
            parts.append(re.escape(pattern[i]))
            i += 1
    return re.compile(r"\A" + "".join(parts) + r"\Z")


def _matches(path: str, patterns: tuple[str, ...]) -> bool:
    normalized = path.replace("\\", "/")
    for pattern in patterns:
        pat = pattern.replace("\\", "/")
        if fnmatch.fnmatch(normalized, pat):
            return True
        if _glob_to_regex(pat).match(normalized):
            return True
        try:
            if PurePosixPath(normalized).match(pat):
                return True
        except (ValueError, OSError):
            pass
    return False


def sync_github_source(spec: SourceSpec, cache_root: Path) -> CachedSource:
    if not spec.repository or "/" not in spec.repository:
        raise ValueError("source repository must be owner/repository")
    try:
        commit = _request(f"{GITHUB_API}/repos/{spec.repository}/commits/{spec.ref}").get("sha", "")
    except GitHubSourceError as exc:
        raise GitHubSourceError(f"source {spec.source_id} has an invalid or unavailable ref {spec.ref}") from exc
    if not isinstance(commit, str) or len(commit) < 12:
        raise GitHubSourceError("GitHub source did not return a commit SHA")
    tree = _request(f"{GITHUB_API}/repos/{spec.repository}/git/trees/{commit}?recursive=1")
    entries = tree.get("tree", []) if isinstance(tree, dict) else []
    selected = [item for item in entries if isinstance(item, dict) and item.get("type") == "blob" and isinstance(item.get("path"), str) and Path(item["path"]).suffix.lower() in TEXT_SUFFIXES and _matches(item["path"], spec.include)]
    selected.sort(key=lambda item: item["path"])
    if len(selected) > spec.max_files:
        selected = selected[:spec.max_files]
    destination = (cache_root / spec.source_id / commit).resolve()
    files: list[Path] = []
    total = 0
    manifest_files = []
    for item in selected:
        size = int(item.get("size", 0) or 0)
        if size <= 0 or total + size > spec.max_bytes:
            continue
        target = (destination / item["path"]).resolve()
        try:
            target.relative_to(destination)
        except ValueError as exc:
            raise GitHubSourceError("GitHub path escaped source cache") from exc
        if not target.exists():
            encoded_path = urllib.parse.quote(item["path"], safe="/")
            raw_headers = {"User-Agent": "OpenTgtyLab-Knowledge"}
            token_header = _github_headers().get("Authorization")
            if token_header:
                raw_headers["Authorization"] = token_header
            raw_request = urllib.request.Request(
                f"https://raw.githubusercontent.com/{spec.repository}/{commit}/{encoded_path}",
                headers=raw_headers,
            )
            try:
                with urllib.request.urlopen(raw_request, timeout=60) as response:
                    content = response.read()
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
                raise GitHubSourceError("GitHub raw file request failed") from exc
            if len(content) > size + 1024:
                raise GitHubSourceError("GitHub source size changed during sync")
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            except OSError:
                continue
        try:
            content = target.read_bytes()
        except OSError:
            continue
        total += len(content)
        files.append(target)
        manifest_files.append({"path": item["path"], "blob_sha": item.get("sha", ""), "sha256": sha256_bytes(content), "bytes": len(content)})
    status = {
        "source_id": spec.source_id, "repository": spec.repository, "ref": spec.ref,
        "commit": commit, "license": spec.license, "mode": spec.mode, "parser": spec.parser,
        "categories": spec.categories, "files": manifest_files,
    }
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "source.json").write_text(canonical_json(status, indent=2) + "\n", encoding="utf-8")
    return CachedSource(spec=spec, commit=commit, root=destination, tree_sha256=sha256_bytes(canonical_json(manifest_files).encode("utf-8")), files=tuple(files))
