#!/usr/bin/env python3
"""OpenTgtyLab supervisor CLI for bootstrap, local runs, and status."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from opentgtylab_orchestrator.blackboard import CaseBlackboard
from opentgtylab_orchestrator.prompting.bootstrap import SessionBootstrap
from opentgtylab_orchestrator.prompting.renderer import render_supervisor_prompt
from opentgtylab_skills import SkillRegistry


def bootstrap(case_dir: Path, output: Path) -> None:
    board = CaseBlackboard(case_dir)
    snapshot = board.snapshot()
    state = snapshot["state"]
    registry = SkillRegistry.load(ROOT / "skills-src")
    item = SessionBootstrap(
        session_epoch=int(state.get("supervisor", {}).get("session_epoch", 0)) + 1,
        case_id=str(state.get("slug", "")),
        case_revision=snapshot["revision"],
        case_state_hash=snapshot["state_hash"],
        lab_context={"type": "ctf", "scope_ref": str(board.store.state_path)},
        objective=dict(state.get("objective", {})),
        scope=dict(state.get("scope", {})),
        worker_policy=dict(state.get("policy", {})),
        evidence_policy={"redaction": "required", "artifact_hash": "sha256"},
        required_skill_ids=tuple(item["skill_id"] for item in registry.index()),
        required_skill_digests={item["skill_id"]: item["digest"] for item in registry.index()},
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(item.canonical() + "\n", encoding="utf-8")
    print(output)


def status(case_dir: Path) -> None:
    board = CaseBlackboard(case_dir)
    snapshot = board.snapshot()
    state = snapshot["state"]
    print(json.dumps({
        "case": state.get("slug"),
        "revision": snapshot["revision"],
        "state_hash": snapshot["state_hash"],
        "supervisor": state.get("supervisor", {}),
        "proof": state.get("last_proof_materialization"),
        "completed_capabilities": state.get("blackboard", {}).get("completed_capabilities", []),
    }, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["bootstrap", "status", "prompt", "run"])
    parser.add_argument("case_dir")
    parser.add_argument("--output", default=".opentgtylab/bootstrap.json")
    parser.add_argument("--workers", default="config/orchestrator-workers.json")
    parser.add_argument("--capability", action="append", default=[])
    parser.add_argument("--max-rounds", type=int, default=4)
    args = parser.parse_args()
    case_dir = Path(args.case_dir).resolve()
    output = Path(args.output).resolve()
    try:
        if args.command == "bootstrap":
            bootstrap(case_dir, output)
        elif args.command == "status":
            status(case_dir)
        elif args.command == "run":
            from opentgtylab_orchestrator.factory import build_supervisor
            runner = build_supervisor(ROOT, case_dir, args.max_rounds, Path(args.workers).resolve())
            result = runner.run(args.capability or ["web.recon.surface"])
            print(json.dumps({"status": result.decision.status, "rounds": result.rounds, "reason": result.decision.reason}, ensure_ascii=False))
        else:
            bootstrap(case_dir, output)
            value = json.loads(output.read_text(encoding="utf-8"))
            from opentgtylab_orchestrator.prompting.bootstrap import SessionBootstrap
            item = SessionBootstrap(
                session_epoch=value["session_epoch"], case_id=value["case_id"], case_revision=value["case_revision"],
                case_state_hash=value["case_state_hash"], lab_context=value["lab_context"], objective=value["objective"],
                scope=value["scope"], worker_policy=value["worker_policy"], evidence_policy=value["evidence_policy"],
                required_skill_ids=tuple(value["required_skill_ids"]), required_skill_digests=value.get("required_skill_digests", {}),
                current_plan_ref=value.get("current_plan_ref", ""), assigned_task=value.get("assigned_task", {}),
            )
            print(render_supervisor_prompt(ROOT, item))
    except (FileNotFoundError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
