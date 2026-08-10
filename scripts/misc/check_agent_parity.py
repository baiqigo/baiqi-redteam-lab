#!/usr/bin/env python3
"""Validate the repository's Claude/Codex parity contract without mutating files."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 compatibility
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "config" / "agent-parity.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_manifest(root: Path) -> dict[str, Any]:
    return json.loads((root / "config" / "agent-parity.json").read_text(encoding="utf-8"))


def files_under(directory: Path) -> dict[Path, bytes]:
    if not directory.is_dir():
        return {}
    return {
        path.relative_to(directory): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }


def check(root: Path = ROOT) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    manifest_path = root / "config" / "agent-parity.json"
    if not manifest_path.is_file():
        return {"status": "error", "errors": [f"missing manifest: {manifest_path}"], "warnings": []}

    manifest = load_manifest(root)
    if manifest.get("schema_version") != "1.0":
        errors.append("unsupported agent parity manifest schema_version")

    for group in manifest.get("identical_files", []):
        paths = [root / item for item in group]
        missing = [str(path.relative_to(root)) for path in paths if not path.is_file()]
        if missing:
            errors.append(f"missing parity files: {', '.join(missing)}")
            continue
        hashes = {sha256(path) for path in paths}
        if len(hashes) != 1:
            errors.append("parity hash mismatch: " + ", ".join(str(path.relative_to(root)) for path in paths))

    for document in manifest.get("translated_documents", []):
        files = document.get("files", [])
        if not document.get("reason"):
            errors.append(f"translated document lacks rationale: {files}")
        for item in files:
            if not (root / item).is_file():
                errors.append(f"translated document missing: {item}")

    for resource in manifest.get("shared_resources", []):
        if not (root / resource).exists():
            errors.append(f"shared resource missing: {resource}")
    for path in manifest.get("excluded_runtime_paths", []):
        if not path:
            errors.append("empty runtime exclusion")

    source = root / manifest["owned_skill_source"]
    destination = root / manifest["owned_skill_destination"]
    source_files = files_under(source)
    destination_files = files_under(destination)
    if not source_files:
        errors.append(f"no project skills found: {source.relative_to(root)}")
    missing = sorted(set(source_files) - set(destination_files))
    changed = sorted(path for path in set(source_files) & set(destination_files) if source_files[path] != destination_files[path])
    if missing:
        errors.append(f"Codex skill mirror missing {len(missing)} owned file(s)")
    if changed:
        errors.append(f"Codex skill mirror changed {len(changed)} owned file(s)")
    unmanaged = sorted(set(destination_files) - set(source_files))
    if unmanaged:
        warnings.append(f"Codex skill mirror contains {len(unmanaged)} unmanaged file(s), preserved by design")

    for board in ("ctf-website", "apk-reverse", "pe-reverse", "general"):
        if not (root / "kb" / board / "techniques").is_dir():
            errors.append(f"knowledge board missing: kb/{board}/techniques")

    mcp_path = root / ".mcp.json"
    codex_path = root / ".codex" / "config.toml"
    try:
        claude_servers = json.loads(mcp_path.read_text(encoding="utf-8-sig")).get("mcpServers", {})
        codex_servers = tomllib.loads(codex_path.read_text(encoding="utf-8")).get("mcp_servers", {})
    except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
        errors.append(f"unable to parse MCP configuration: {exc}")
        claude_servers, codex_servers = {}, {}
    for name in manifest.get("required_codex_mcp_servers", []):
        if name not in claude_servers:
            errors.append(f"Claude MCP registration missing: {name}")
        if name not in codex_servers:
            errors.append(f"Codex MCP registration missing: {name}")
    knowledge = codex_servers.get("knowledge_database", {})
    if knowledge:
        if knowledge.get("args") != ["scripts/knowledge_mcp.py"]:
            errors.append("Codex knowledge_database launcher mismatch")
        if knowledge.get("env", {}).get("OPEN_TGTYLAB_ROOT") != ".":
            errors.append("Codex knowledge_database workspace root mismatch")

    gui_source = root / "codex-files" / "codex-config-bundle" / "gpt5.5-unrestricted.md"
    if not gui_source.is_file():
        errors.append("Codex GUI bundle instruction source missing")
    installer = (root / "installer.py").read_text(encoding="utf-8")
    if 'ROOT / "codex-files" / "codex-config-bundle" / "gpt5.5-unrestricted.md"' not in installer:
        errors.append("GUI installer does not use canonical Codex bundle source")

    stale = "ctf_autopilot.py"
    for path in (root / "AGENTS.md", root / ".claude" / "workflows" / "ctf-24h-round.js"):
        if path.is_file() and stale in path.read_text(encoding="utf-8"):
            errors.append(f"stale workflow reference: {path.relative_to(root)}")

    return {
        "status": "error" if errors else "ok",
        "errors": errors,
        "warnings": warnings,
        "skill_files": len(source_files),
        "unmanaged_skill_files": len(unmanaged),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    result = check(args.root.resolve())
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"agent parity: {result['status']}")
        for warning in result["warnings"]:
            print(f"warning: {warning}")
        for error in result["errors"]:
            print(f"error: {error}")
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
