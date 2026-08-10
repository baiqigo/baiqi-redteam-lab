#!/usr/bin/env python3
"""Offline stage planner for blackbox-vuln-orchestrator.

The planner never contacts a target or launches a scanner.  It turns a local,
redacted case-state JSON into the next mandatory *workflow* stage and its
approved evidence-producing tool order.  Vulnerability-specific choices remain
the responsibility of next_action.py after the surface has been modeled.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ROUTER = ROOT / "scripts" / "next_action.py"

PHASES = {
    "INTAKE",
    "SCOPE_LOCKED",
    "BASELINE_READY",
    "ASSET_MAPPED",
    "SURFACE_MODELED",
    "HYPOTHESES_RANKED",
    "VALIDATION_RUNNING",
    "PROVEN",
    "INCONCLUSIVE",
    "NEEDS_OPERATOR",
    "WAIT_FOR_NEW_SIGNAL",
    "EXHAUSTED",
}
TERMINAL = {"PROVEN", "INCONCLUSIVE", "NEEDS_OPERATOR", "WAIT_FOR_NEW_SIGNAL", "EXHAUSTED"}


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read JSON from {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return data


def load_router() -> Any:
    spec = importlib.util.spec_from_file_location("next_action", ROUTER)
    if spec is None or spec.loader is None:
        raise ValueError("Cannot load next_action.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def has_scope(state: dict[str, Any]) -> tuple[bool, list[str]]:
    auth = state.get("authorization")
    if not isinstance(auth, dict):
        auth = {}
    missing: list[str] = []
    if auth.get("declared") is not True:
        missing.append("authorization_declared")
    if auth.get("scope_locked") is not True:
        missing.append("scope_locked")
    return not missing, missing


def step(step_id: str, purpose: str, tools: list[str], outputs: list[str], stop: list[str]) -> dict[str, Any]:
    return {
        "id": step_id,
        "purpose": purpose,
        "tools": tools,
        "outputs": outputs,
        "stop_if": stop,
    }


def workplan(state: dict[str, Any]) -> dict[str, Any]:
    """Return only local planning metadata; never generate payloads or requests."""
    phase = str(state.get("phase", "INTAKE"))
    case_id = state.get("case_id", state.get("case_slug", "unknown"))
    scoped, missing = has_scope(state)
    report: dict[str, Any] = {
        "case_id": case_id,
        "phase": phase,
        "decision": "",
        "global_blockers": missing,
        "steps": [],
        "handoff": None,
    }

    if not scoped:
        report["decision"] = "NEEDS_SCOPE_OR_AUTHORIZATION"
        report["steps"] = [step(
            "scope-gate",
            "先记录授权、允许 host/path/account、速率和禁止动作；不产生目标请求。",
            ["Hunter workspace/case status", "Hunter scope_set/scope_check（仅在已获授权时）"],
            ["case meta", "locked scope", "explicit limitations"],
            ["authorization or scope is absent", "target expansion is requested without approval"],
        )]
        return report

    if phase not in PHASES:
        report["decision"] = "REVIEW_CASE_PHASE"
        report["steps"] = [step(
            "state-repair",
            "phase 不属于主状态机；先修正本地 case state，再进行任何工具动作。",
            ["case-state review", "workflow.md"],
            ["normalized phase", "reason for correction"],
            ["phase cannot be evidenced"],
        )]
        return report

    if phase == "INTAKE":
        report["decision"] = "LOCK_SCOPE_AND_CASE"
        report["steps"] = [step(
            "scope-and-case",
            "将已声明授权写入 case、锁定 host/path/account 边界并记录速率/禁止动作。",
            ["Hunter workspace_health", "Hunter case open/update", "Hunter scope status"],
            ["scope", "case state", "operator constraints"],
            ["new host or third-party asset lacks explicit scope"],
        )]
        return report

    if phase == "SCOPE_LOCKED":
        report["decision"] = "RUN_BASELINE"
        report["steps"] = [
            step(
                "environment-preflight",
                "只检查本地 Hunter、Chrome、Burp 和 Kali/ARL 的可用性；缺失工具只记 blocker。",
                ["hunter_workspace_health", "Chrome/Burp availability", "Kali Docker health/tool catalog"],
                ["tool availability", "identity/auth requirements", "rate and OAST prerequisites"],
                ["tool absent", "login/captcha needs an operator"],
            ),
            step(
                "host-baseline",
                "为已在 scope 内的 host/身份建立正常页、软 404、redirect、WAF/限流和响应指纹对照。",
                ["Chrome normal flow", "Burp HTTP/2 baseline", "Hunter evidence save"],
                ["baseline request/response summaries", "soft-404 control", "WAF classification"],
                ["timeout/WAF/captcha treated as a finding", "new host is inferred from DNS/CDN"],
            ),
        ]
        return report

    if phase == "BASELINE_READY":
        report["decision"] = "MAP_AUTHORIZED_ASSETS"
        report["steps"] = [
            step(
                "passive-asset-candidates",
                "收集带来源与时间的被动资产候选，逐条回到 scope 和 baseline，不把历史结果当活体证据。",
                ["authorized FOFA/passive source", "Hunter fast_recon/tech_detect", "asset-intel-decision"],
                ["candidate host/port/stack/source tags", "out-of-scope quarantine list"],
                ["candidate is outside scope", "historical record is used as proof"],
            ),
            step(
                "bounded-active-confirmation",
                "只对已锁定的候选执行低成本确认；目录/端口/ARL 仅在本地预检、速率和范围允许后作为候选信号来源。",
                ["Hunter surface/recon primitives", "Kali allowlisted directory tools", "ARL only if installed and scope-locked"],
                ["live host/port evidence", "soft-404-filtered paths", "technology observations"],
                ["broad scan", "third-party/CDN backend expansion", "candidate lacks baseline"],
            ),
        ]
        return report

    if phase == "ASSET_MAPPED":
        report["decision"] = "MODEL_APPLICATION_SURFACE"
        report["steps"] = [
            step(
                "browser-and-burp-capture",
                "用正常业务流程建模页面、认证分支和原始协议流量。",
                ["Chrome Network/console", "Burp HTTP/2 history/Repeater baseline"],
                ["endpoint/method/parameter/auth/object-id map", "XHR/fetch/WebSocket traces"],
                ["manual replay changes unrelated variables", "authentication wall requires operator"],
            ),
            step(
                "javascript-and-api-model",
                "从已捕获的 JS、OpenAPI、GraphQL/gRPC/WebSocket 线索建立接口模型；扫描候选必须回到原始流量。",
                ["hunter_js_*", "hunt-spa-api", "protocol-specific specialist only after signal"],
                ["JS/API routes", "schema/version/protocol signals", "CVE applicability facts"],
                ["source map or scanner hit is treated as a confirmed vulnerability"],
            ),
        ]
        return report

    if phase in {"SURFACE_MODELED", "HYPOTHESES_RANKED"}:
        router = load_router()
        rules = router.load_json(ROOT / "references" / "routing-rules.json")
        next_report = router.route(state, rules)
        report["decision"] = "ROUTE_EVIDENCE_TO_SPECIALIST"
        report["steps"] = [step(
            "offline-hypothesis-routing",
            "基于 case 中已保存的原始信号、capability 和已否定假设选择最多三条路线。",
            ["scripts/next_action.py", "selected local SKILL.md", "project KB"],
            ["ranked hypotheses", "missing prerequisites", "oracle and stop conditions"],
            ["route lacks scope/baseline/capability", "previously DISPROVEN route is retried without new evidence"],
        )]
        report["handoff"] = next_report
        return report

    if phase == "VALIDATION_RUNNING":
        report["decision"] = "CAPTURE_EVIDENCE_AND_UPDATE_CASE"
        report["steps"] = [step(
            "single-variable-validation",
            "只执行已选专项的 baseline → probe → post-baseline；一轮只回答一个问题。",
            ["selected specialist Skill", "Burp HTTP/2", "hunter_experiment_run when applicable"],
            ["redacted pre/probe/post evidence", "oracle result", "rollback/cleanup record"],
            ["WAF/captcha/rate-limit/timeout is upgraded to positive evidence", "scope or rollback boundary breaks"],
        ),
        step(
            "case-and-chain-update",
            "保存证据、写入原子 observation/attempt，只有 confirmed primitive 才进入 chain review。",
            ["hunter_evidence_save", "hunter_case_update", "triage-validation/chain-review"],
            ["evidence id", "attempted_hypothesis", "next signal or terminal reason"],
            ["primitive is assumed to be RCE", "no evidence supports the next chain hop"],
        )]
        return report

    report["decision"] = "NO_AUTOMATIC_ACTION"
    report["steps"] = [step(
        "terminal-review",
        "当前状态要求保留证据、等待操作者或等待新信号；不扩展扫描。",
        ["case-state review", "evidence hygiene"],
        ["terminal reason", "reopen condition"],
        ["repeat target-facing activity without a new signal"],
    )]
    return report


def markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Stage Workplan — {report['case_id']}",
        "",
        f"- 阶段：`{report['phase']}`",
        f"- 决策：`{report['decision']}`",
        "- 模式：`offline planning only`（不发请求、不启动扫描、不生成 payload）",
        "",
    ]
    if report["global_blockers"]:
        lines += ["## 全局阻塞", "", "缺失：`" + "`, `".join(report["global_blockers"]) + "`。", ""]
    for item in report["steps"]:
        lines += [f"## {item['id']}", "", item["purpose"], ""]
        lines.append("- 工具顺序：" + " → ".join(f"`{x}`" for x in item["tools"]))
        lines.append("- 产物：" + "；".join(item["outputs"]))
        lines.append("- 停止条件：" + "；".join(item["stop_if"]))
        lines.append("")
    handoff = report.get("handoff")
    if isinstance(handoff, dict):
        lines += ["## 专项路由交接", "", f"`next_action.py` 决策：`{handoff.get('decision')}`。"]
        for candidate in handoff.get("recommended", [])[:3]:
            if isinstance(candidate, dict):
                lines.append(f"- `{candidate.get('id')}` → `{candidate.get('skill')}`：{candidate.get('oracle')}")
        for candidate in handoff.get("prerequisites", [])[:3]:
            if isinstance(candidate, dict):
                missing = ", ".join(candidate.get("missing_capabilities", []))
                lines.append(f"- `{candidate.get('id')}` 先补：{missing}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline phase-to-tool-order planner")
    parser.add_argument("case_state", type=Path, help="Path to a local redacted case-state JSON")
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    args = parser.parse_args()
    try:
        report = workplan(load_json(args.case_state))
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
