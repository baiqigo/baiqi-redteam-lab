#!/usr/bin/env python3
"""Offline integrity checks for the blackbox-vuln-orchestrator skill suite.

This script makes no network request and never executes target-facing tooling.  It
checks only local routing metadata, synthetic fixtures, the shared Skill contract,
KB coverage declarations, and values forbidden in the public migration tree.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = ROOT.parent
WORKSPACE_ROOT = ROOT.parents[2]
RULES_PATH = ROOT / "references" / "routing-rules.json"
COVERAGE_PATH = ROOT / "references" / "kb-coverage.json"
TECHNIQUE_COVERAGE_PATH = ROOT / "references" / "technique-coverage.json"
KB_ROOT = WORKSPACE_ROOT / "kb" / "ctf-website" / "techniques"
ASSETS = ROOT / "assets"
REQUIRED_ORCHESTRATOR_FILES = (
    ROOT / "scripts" / "stage_workplan.py",
    ROOT / "scripts" / "test_stage_workplan.py",
    ROOT / "references" / "stage-workplan.md",
    ROOT / "references" / "decomposition-audit.md",
)

# Concrete values from private historical material. Generic placeholders such as
# Cookie: <session> are deliberately not considered secrets.
FORBIDDEN = (
    re.compile(r"160\.202\.241\.79"),
    re.compile(r"(?i)E:\\xiazai\\"),
    re.compile(r"(?i)-----BEGIN(?: [A-Z]+)? PRIVATE KEY-----"),
)
CONTRACT_HEADINGS = (
    "## 0. Engagement Gate",
    "## 1. Trigger Signals",
)
ORACLE_MARKERS = ("## 4. Oracle", "## 4. Oracle /", "## 4. Oracle / False Positives")
VALID_COVERAGE_STATUS = {"covered", "conditional", "reference-only"}
VALID_TECHNIQUE_COVERAGE_STATUS = {"covered", "conditional", "reference-only", "workflow"}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def error(errors: list[str], message: str) -> None:
    errors.append(message)


def nonempty_string_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) and item for item in value)


def check_rules(errors: list[str]) -> tuple[set[str], set[str]]:
    try:
        data = load_json(RULES_PATH)
    except (OSError, json.JSONDecodeError) as exc:
        error(errors, f"cannot parse routing rules: {exc}")
        return set(), set()
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        error(errors, "routing rules root requires a rules array")
        return set(), set()

    identifiers: set[str] = set()
    referenced_skills: set[str] = set()
    for index, rule in enumerate(data["rules"]):
        label = f"rule[{index}]"
        if not isinstance(rule, dict):
            error(errors, f"{label} is not an object")
            continue
        rule_id = rule.get("id")
        skill = rule.get("skill")
        if not isinstance(rule_id, str) or not rule_id:
            error(errors, f"{label} has no non-empty id")
        elif rule_id in identifiers:
            error(errors, f"duplicate route id: {rule_id}")
        else:
            identifiers.add(rule_id)
        if not isinstance(skill, str) or not skill:
            error(errors, f"{label} has no skill")
        else:
            referenced_skills.add(skill)
            if not (SKILLS_ROOT / skill / "SKILL.md").is_file():
                error(errors, f"{label} points to missing local skill: {skill}")
        for field in ("phase", "all", "any", "requires", "kb", "tools", "stop_if"):
            if not nonempty_string_list(rule.get(field)):
                error(errors, f"{label}.{field} must be an array of non-empty strings")
        if not isinstance(rule.get("oracle"), str) or not rule["oracle"].strip():
            error(errors, f"{label}.oracle must be a non-empty string")
        required = set(rule.get("requires", []))
        if not {"authorization_declared", "scope_locked"}.issubset(required):
            error(errors, f"{label} must require authorization_declared and scope_locked")
    return identifiers, referenced_skills


def check_routed_skill_contract(errors: list[str], referenced_skills: set[str]) -> None:
    """Every executable route shares one small, auditable specialist contract."""
    for name in sorted(referenced_skills):
        path = SKILLS_ROOT / name / "SKILL.md"
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError as exc:
            error(errors, f"cannot read routed skill {name}: {exc}")
            continue
        for heading in CONTRACT_HEADINGS:
            if heading not in text:
                error(errors, f"{name} lacks required routed-skill heading: {heading}")
        if not any(marker in text for marker in ORACLE_MARKERS):
            error(errors, f"{name} lacks an Oracle section")
        if "## 5." not in text:
            error(errors, f"{name} lacks stop/evidence/routing section")


def check_fixtures(errors: list[str]) -> None:
    paths = sorted(ASSETS.glob("routing-fixture-*.json"))
    if not paths:
        error(errors, "no routing fixtures found")
    for path in paths:
        try:
            fixture = load_json(path)
        except (OSError, json.JSONDecodeError) as exc:
            error(errors, f"invalid fixture {path.name}: {exc}")
            continue
        if not isinstance(fixture, dict):
            error(errors, f"fixture {path.name} root is not an object")
            continue
        auth = fixture.get("authorization")
        if not isinstance(auth, dict) or not isinstance(auth.get("declared"), bool) or not isinstance(auth.get("scope_locked"), bool):
            error(errors, f"fixture {path.name} lacks boolean authorization.declared/scope_locked")
        for field in ("observations", "capabilities", "attempted_hypotheses"):
            if field not in fixture or not isinstance(fixture[field], list):
                error(errors, f"fixture {path.name} lacks list field: {field}")


def check_kb_coverage(errors: list[str], route_ids: set[str]) -> int:
    try:
        data = load_json(COVERAGE_PATH)
    except (OSError, json.JSONDecodeError) as exc:
        error(errors, f"cannot parse kb coverage manifest: {exc}")
        return 0
    categories = data.get("categories") if isinstance(data, dict) else None
    if not isinstance(categories, list):
        error(errors, "kb coverage manifest requires a categories array")
        return 0

    discovered = {path.name for path in KB_ROOT.iterdir() if path.is_dir()} if KB_ROOT.is_dir() else set()
    declared: set[str] = set()
    for index, item in enumerate(categories):
        label = f"kb-coverage[{index}]"
        if not isinstance(item, dict):
            error(errors, f"{label} is not an object")
            continue
        kb = item.get("kb")
        if not isinstance(kb, str) or not kb:
            error(errors, f"{label}.kb must be a non-empty string")
            continue
        if kb in declared:
            error(errors, f"duplicate KB coverage category: {kb}")
        declared.add(kb)
        if not nonempty_string_list(item.get("topics")) or not item["topics"]:
            error(errors, f"{label}.topics must be a non-empty array of strings")
        routes = item.get("routes")
        if not isinstance(routes, list) or not all(isinstance(route, str) and route for route in routes):
            error(errors, f"{label}.routes must be an array of non-empty strings")
            routes = []
        for route in routes:
            if route not in route_ids:
                error(errors, f"{label} references unknown route id: {route}")
        status = item.get("status")
        if status not in VALID_COVERAGE_STATUS:
            error(errors, f"{label}.status must be one of {sorted(VALID_COVERAGE_STATUS)}")
        if status == "covered" and not routes:
            error(errors, f"{label} is covered but has no route")
        if status != "covered" and not isinstance(item.get("reason"), str):
            error(errors, f"{label} must explain conditional/reference-only coverage")

    if discovered and declared != discovered:
        missing, stale = sorted(discovered - declared), sorted(declared - discovered)
        if missing:
            error(errors, "KB categories missing from coverage manifest: " + ", ".join(missing))
        if stale:
            error(errors, "stale KB categories in coverage manifest: " + ", ".join(stale))
    return len(declared)


def check_technique_coverage(errors: list[str], route_ids: set[str]) -> int:
    """Require an explicit disposition for every project Web/CTF technique file."""
    try:
        data = load_json(TECHNIQUE_COVERAGE_PATH)
    except (OSError, json.JSONDecodeError) as exc:
        error(errors, f"cannot parse technique coverage manifest: {exc}")
        return 0

    techniques = data.get("techniques") if isinstance(data, dict) else None
    if not isinstance(techniques, list):
        error(errors, "technique coverage manifest requires a techniques array")
        return 0

    discovered = (
        {path.relative_to(KB_ROOT).as_posix() for path in KB_ROOT.rglob("*.md")}
        if KB_ROOT.is_dir()
        else set()
    )
    declared: set[str] = set()
    for index, item in enumerate(techniques):
        label = f"technique-coverage[{index}]"
        if not isinstance(item, dict):
            error(errors, f"{label} is not an object")
            continue

        technique_path = item.get("path")
        if not isinstance(technique_path, str) or not technique_path or Path(technique_path).is_absolute():
            error(errors, f"{label}.path must be a non-empty relative string")
            continue
        normalized_path = Path(technique_path).as_posix()
        if normalized_path != technique_path or ".." in Path(technique_path).parts:
            error(errors, f"{label}.path must be normalized and stay within the KB")
        if normalized_path in declared:
            error(errors, f"duplicate technique coverage path: {normalized_path}")
        declared.add(normalized_path)

        topic = item.get("topic")
        if not isinstance(topic, str) or not topic.strip():
            error(errors, f"{label}.topic must be a non-empty string")

        routes = item.get("routes")
        if not isinstance(routes, list) or not all(isinstance(route, str) and route for route in routes):
            error(errors, f"{label}.routes must be an array of non-empty strings")
            routes = []
        for route in routes:
            if route not in route_ids:
                error(errors, f"{label} references unknown route id: {route}")

        status = item.get("status")
        if status not in VALID_TECHNIQUE_COVERAGE_STATUS:
            error(errors, f"{label}.status must be one of {sorted(VALID_TECHNIQUE_COVERAGE_STATUS)}")
            continue
        if status in {"covered", "conditional"} and not routes:
            error(errors, f"{label} is {status} but has no route")
        if status in {"conditional", "reference-only"}:
            reason = item.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                error(errors, f"{label} must explain {status} coverage")

    if discovered and declared != discovered:
        missing, stale = sorted(discovered - declared), sorted(declared - discovered)
        if missing:
            error(errors, "KB technique files missing from coverage manifest: " + ", ".join(missing))
        if stale:
            error(errors, "stale technique files in coverage manifest: " + ", ".join(stale))
    return len(declared)


def check_orchestrator_resources(errors: list[str]) -> None:
    """Keep stage-level tool order and the decomposition audit under versioned checks."""
    for path in REQUIRED_ORCHESTRATOR_FILES:
        if not path.is_file():
            error(errors, f"missing required orchestrator resource: {path.relative_to(ROOT)}")
    try:
        main_skill = (ROOT / "SKILL.md").read_text(encoding="utf-8-sig")
    except OSError as exc:
        error(errors, f"cannot read orchestrator SKILL.md: {exc}")
        return
    for marker in ("stage_workplan.py", "stage-workplan.md", "decomposition-audit.md"):
        if marker not in main_skill:
            error(errors, f"orchestrator SKILL.md does not link required resource: {marker}")


def check_sensitive(errors: list[str]) -> None:
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".md", ".json", ".py", ".yaml", ".yml"}:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for pattern in FORBIDDEN:
            if pattern.search(text):
                error(errors, f"forbidden private/target value in {path.relative_to(ROOT)}: {pattern.pattern}")


def main() -> int:
    errors: list[str] = []
    route_ids, referenced = check_rules(errors)
    check_routed_skill_contract(errors, referenced)
    check_fixtures(errors)
    category_count = check_kb_coverage(errors, route_ids)
    technique_count = check_technique_coverage(errors, route_ids)
    check_orchestrator_resources(errors)
    check_sensitive(errors)
    if errors:
        print("Skill-suite audit failed:", file=sys.stderr)
        print("\n".join(f"- {item}" for item in errors), file=sys.stderr)
        return 1
    fixture_count = len(list(ASSETS.glob("routing-fixture-*.json")))
    print(
        f"PASS: {len(referenced)} routed skills, {fixture_count} synthetic fixtures, "
        f"{category_count} KB categories, {technique_count} KB technique files, "
        "no forbidden private target values."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
