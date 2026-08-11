from __future__ import annotations

import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
import json

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from opentgtylab_skills.registry import SkillRegistry


def test_skill_manifest_schema_and_instances_are_valid():
    schema = json.loads((ROOT / "schemas" / "skill-manifest-v1.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    for path in sorted((ROOT / "skills-src").glob("**/manifest.yaml")):
        value = json.loads(path.read_text(encoding="utf-8"))
        assert list(validator.iter_errors(value)) == []


def test_registry_loads_vertical_slice_and_stable_index():
    registry = SkillRegistry.load(ROOT / "skills-src")
    index = registry.index()
    assert [item["skill_id"] for item in index] == [
        "evidence.verifier",
        "recon.asset-mapping",
        "recon.url-case",
        "validation.evidence-merge",
        "validation.identity-isolated",
        "web.recon",
        "web.sqli-validation",
    ]
    assert all(len(item["digest"]) == 64 for item in index)


def test_registry_routes_by_capability_cli_and_preconditions():
    registry = SkillRegistry.load(ROOT / "skills-src")
    recon = registry.route("web.recon.surface", "claude-code", {"scope": {"target_allowed": True}})
    assert recon.skill_id == "web.recon"
    sqli = registry.route(
        "web.sqli.validate",
        "codex",
        {"scope": {"target_allowed": True}, "input": {"baseline_evidence": ["ev-1"]}},
    )
    assert sqli.skill_id == "web.sqli-validation"
    with pytest.raises(ValueError, match="baseline-present"):
        registry.route("web.sqli.validate", "codex", {"scope": {"target_allowed": True}, "input": {}})
    with pytest.raises(KeyError, match="no skill"):
        registry.route("unknown", "generic", {})


def test_manifest_procedure_has_checkable_completion_criteria():
    registry = SkillRegistry.load(ROOT / "skills-src")
    for item in registry.index():
        manifest = registry.get(item["skill_id"])
        assert all(step["completion"].strip() for step in manifest.data["procedure"])
        assert manifest.data["graph"]["produces"]
