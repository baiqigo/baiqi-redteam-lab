#!/usr/bin/env python3
"""Offline next-action router for blackbox-vuln-orchestrator.

It deliberately does not send requests, generate payloads, or alter a target.
It evaluates only the evidence recorded in a JSON case state against local routing rules.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RULES_PATH = ROOT / "references" / "routing-rules.json"


def as_set(value: Any) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {str(item) for item in value if isinstance(item, (str, int, float))}


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read JSON from {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return data


def normalise(state: dict[str, Any]) -> tuple[set[str], str, set[str]]:
    auth = state.get("authorization", {})
    if not isinstance(auth, dict):
        auth = {}
    capabilities = as_set(state.get("capabilities"))
    if auth.get("declared") is True:
        capabilities.add("authorization_declared")
    if auth.get("scope_locked") is True:
        capabilities.add("scope_locked")
    observations = as_set(state.get("observations"))
    phase = str(state.get("phase", "INTAKE"))
    return observations, phase, capabilities


def prior_attempts(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    attempts: dict[str, dict[str, Any]] = {}
    raw = state.get("attempted_hypotheses", [])
    if not isinstance(raw, list):
        return attempts
    for item in raw:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            attempts[item["id"]] = item
    return attempts


def evaluate_rule(
    rule: dict[str, Any], observations: set[str], phase: str, capabilities: set[str], attempts: dict[str, dict[str, Any]]
) -> dict[str, Any] | None:
    allowed_phases = as_set(rule.get("phase"))
    if phase not in allowed_phases:
        return None

    required_signals = as_set(rule.get("all"))
    any_signals = as_set(rule.get("any"))
    missing_signals = sorted(required_signals - observations)
    any_matched = sorted(any_signals & observations)
    if missing_signals:
        return None
    if any_signals and not any_matched:
        return None

    required_capabilities = as_set(rule.get("requires"))
    missing_capabilities = sorted(required_capabilities - capabilities)
    previous = attempts.get(str(rule.get("id")), {})
    previous_result = str(previous.get("result", "")).upper()
    hard_stopped = previous_result in {"DISPROVEN", "EXHAUSTED", "OUT_OF_SCOPE"}

    matched_count = len(required_signals & observations) + len(any_matched)
    score = int(rule.get("base_score", 0)) + matched_count * 7
    if missing_capabilities:
        score -= len(missing_capabilities) * 18
    if previous_result in {"INCONCLUSIVE", "BLOCKED"}:
        score -= 20
    if hard_stopped:
        score -= 100

    return {
        "id": rule.get("id"),
        "title": rule.get("title"),
        "status": "READY" if not missing_capabilities and not hard_stopped else "PREREQUISITE_REQUIRED" if not hard_stopped else "SUPPRESSED",
        "score": score,
        "matched_signals": sorted(required_signals & observations) + any_matched,
        "missing_capabilities": missing_capabilities,
        "previous_result": previous_result or None,
        "reopen_if": previous.get("reopen_if") if isinstance(previous, dict) else None,
        "skill": rule.get("skill"),
        "skill_path": f".agents/skills/{rule.get('skill')}/SKILL.md" if isinstance(rule.get("skill"), str) else None,
        "kb": rule.get("kb", []),
        "tools": rule.get("tools", []),
        "oracle": rule.get("oracle"),
        "stop_if": rule.get("stop_if", []),
    }


def route(state: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    observations, phase, capabilities = normalise(state)
    missing_global: list[str] = []
    if "authorization_declared" not in capabilities:
        missing_global.append("authorization_declared")
    if "scope_locked" not in capabilities:
        missing_global.append("scope_locked")

    result: dict[str, Any] = {
        "case_id": state.get("case_id", state.get("case_slug", "unknown")),
        "phase": phase,
        "observations": sorted(observations),
        "capabilities": sorted(capabilities),
        "global_blockers": missing_global,
        "recommended": [],
        "prerequisites": [],
        "suppressed": [],
        "decision": "",
    }
    if missing_global:
        result["decision"] = "NEEDS_SCOPE_OR_AUTHORIZATION"
        result["prerequisites"] = [{
            "title": "锁定授权与范围",
            "missing_capabilities": missing_global,
            "reason": "主 Skill 不会为未声明授权或未锁定范围的目标生成测试行动。",
        }]
        return result

    attempts = prior_attempts(state)
    candidates = []
    for rule in rules.get("rules", []):
        if isinstance(rule, dict):
            evaluated = evaluate_rule(rule, observations, phase, capabilities, attempts)
            if evaluated:
                candidates.append(evaluated)

    ready = sorted((item for item in candidates if item["status"] == "READY"), key=lambda item: item["score"], reverse=True)
    prereq = sorted((item for item in candidates if item["status"] == "PREREQUISITE_REQUIRED"), key=lambda item: item["score"], reverse=True)
    suppressed = sorted((item for item in candidates if item["status"] == "SUPPRESSED"), key=lambda item: item["score"], reverse=True)
    result["recommended"] = ready[:3]
    result["prerequisites"] = prereq[:3]
    result["suppressed"] = suppressed
    if ready:
        result["decision"] = "PROCEED_WITH_TOP_RANKED_HYPOTHESES"
    elif prereq:
        result["decision"] = "WAIT_FOR_PREREQUISITES"
    else:
        result["decision"] = "WAIT_FOR_NEW_SIGNAL"
    return result


def markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Next Action — {report['case_id']}",
        "",
        f"- 阶段：`{report['phase']}`",
        f"- 决策：`{report['decision']}`",
        f"- 观测信号：{', '.join(report['observations']) or '（无）'}",
        "",
    ]
    if report["global_blockers"]:
        lines += ["## 全局阻塞", "", "缺失：`" + "`, `".join(report["global_blockers"]) + "`。先补齐授权和范围，不生成测试动作。", ""]
        return "\n".join(lines)

    def section(title: str, entries: list[dict[str, Any]], max_items: int | None = None) -> None:
        if not entries:
            return
        lines.extend([f"## {title}", ""])
        for item in entries[:max_items]:
            lines.append(f"### {item.get('id', 'prerequisite')} — {item.get('title', '')}")
            if item.get("score") is not None:
                lines.append(f"- Score：`{item['score']}`")
            if item.get("matched_signals"):
                lines.append("- 触发信号：`" + "`, `".join(item["matched_signals"]) + "`")
            if item.get("missing_capabilities"):
                lines.append("- 先补条件：`" + "`, `".join(item["missing_capabilities"]) + "`")
            if item.get("skill"):
                lines.append(f"- 先读取专项 Skill：`{item['skill']}`")
            if item.get("skill_path"):
                lines.append(f"- 本地加载路径：`{item['skill_path']}`")
            if item.get("kb"):
                lines.append("- KB：" + "；".join(f"`{x}`" for x in item["kb"]))
            if item.get("tools"):
                lines.append("- 工具顺序：" + " → ".join(f"`{x}`" for x in item["tools"]))
            if item.get("oracle"):
                lines.append(f"- Oracle：{item['oracle']}")
            if item.get("stop_if"):
                lines.append("- 停止条件：" + "；".join(item["stop_if"]))
            if item.get("previous_result"):
                lines.append(f"- 历史结果：`{item['previous_result']}`")
            lines.append("")

    section("推荐行动（最多三条）", report["recommended"], 3)
    section("缺失前置条件", report["prerequisites"], 3)
    section("已压制的重复/否定路线", report["suppressed"])
    if not report["recommended"] and not report["prerequisites"]:
        lines += ["## 下一步", "", "没有与当前证据匹配且可执行的路线。补充新的、范围内的原始信号，或将 case 标记为 `WAIT_FOR_NEW_SIGNAL` / `EXHAUSTED`；不要重复扩大扫描。", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline evidence-to-next-action router")
    parser.add_argument("case_state", type=Path, help="Path to a JSON case state")
    parser.add_argument("--rules", type=Path, default=RULES_PATH, help="Path to routing rules JSON")
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    args = parser.parse_args()
    try:
        state = load_json(args.case_state)
        rules = load_json(args.rules)
        report = route(state, rules)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
