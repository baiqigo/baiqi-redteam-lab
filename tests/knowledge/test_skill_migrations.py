from __future__ import annotations

import hashlib
import json
from pathlib import Path

REQUIRED_HEADINGS = (
    "## 0. Engagement Gate",
    "## 1. Trigger Signals",
    "## 2. Preconditions / Discovery",
    "## 3. Minimal Safe Validation",
    "## 4. Oracle / False Positives",
    "## 5. Stop / Evidence / Routing",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_skill_migration_manifest_and_compact_contracts():
    root = Path(__file__).resolve().parents[2]
    manifest = json.loads((root / "knowledge-sources" / "skill-migration.json").read_text(encoding="utf-8"))
    assert manifest["contract"] == "skill-migration-v1"
    migrated = [item for item in manifest["skills"] if item.get("target")]
    assert {item["skill_id"] for item in migrated} == {"hunt-sqli", "hunt-xss", "hunt-ssrf", "hunt-rce", "hunt-auth-bypass"}
    for item in migrated:
        target = root / ".claude" / "skills" / item["skill_id"] / "SKILL.md"
        compact_source = root / item["target"]["path"]
        assert target.read_bytes() == compact_source.read_bytes()
        assert _sha256(compact_source) == item["target"]["sha256"]
        text = target.read_text(encoding="utf-8")
        assert all(heading in text for heading in REQUIRED_HEADINGS)
        assert "Payload & Detection Patterns" not in text
        assert item["migrate"]
        assert all(section["record_set"] for section in item["migrate"])


def test_arsenal_and_secknowledge_are_tracked_before_removal():
    root = Path(__file__).resolve().parents[2]
    manifest = json.loads((root / "knowledge-sources" / "skill-migration.json").read_text(encoding="utf-8"))
    entries = {item["skill_id"]: item for item in manifest["skills"]}
    assert entries["security-arsenal"]["action"] == "retain_until_heading_migration"
    assert entries["secknowledge-skill"]["action"] == "retain_router_migrate_references"
    assert (root / entries["security-arsenal"]["source"]["path"]).is_file()
    assert (root / entries["secknowledge-skill"]["source"]["path"]).is_file()
