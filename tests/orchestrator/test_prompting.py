from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from opentgtylab_orchestrator.prompting.bootstrap import SessionBootstrap, session_state_hash
from opentgtylab_orchestrator.prompting.providers import adapt_prompt, is_managed
from opentgtylab_orchestrator.prompting.renderer import render_supervisor_prompt, render_worker_prompt


def bootstrap(worker: bool = False) -> SessionBootstrap:
    state = {"workflow_id": "wf-demo", "revision": 4, "scope": {"targets": ["lab.local"]}}
    return SessionBootstrap(
        session_epoch=1,
        case_id="demo",
        case_revision=4,
        case_state_hash=session_state_hash(state),
        lab_context={"type": "ctf", "scope_ref": "cases/demo/workflow.json"},
        objective={"text": "prove fixture"},
        scope=state["scope"],
        worker_policy={"mode": "guided"},
        evidence_policy={"redact": True},
        required_skill_ids=("web.recon",) if worker else (),
        required_skill_digests={"web.recon": "a" * 64} if worker else {},
        assigned_task={"task_id": "task-1"} if worker else {},
    )


def test_bootstrap_detects_stale_revision_and_state():
    item = bootstrap()
    state = {"workflow_id": "wf-demo", "revision": 4, "scope": {"targets": ["lab.local"]}}
    item.validate_state(state, 4)
    with pytest.raises(ValueError, match="stale"):
        item.validate_state(state, 5)
    with pytest.raises(ValueError, match="hash"):
        item.validate_state({**state, "revision": 5}, 4)


def test_rendered_prompts_include_bootstrap_and_declared_skill():
    supervisor = render_supervisor_prompt(ROOT, bootstrap())
    assert "INIT" in supervisor and "open-tgtylab:bootstrap:v1" in supervisor
    worker = render_worker_prompt(ROOT, bootstrap(worker=True), ["# Web Recon Procedure\nDo the bounded work."])
    assert "web.recon" in worker and "Web Recon Procedure" in worker
    with pytest.raises(ValueError, match="every declared skill"):
        render_worker_prompt(ROOT, bootstrap(worker=True), [])


def test_provider_artifacts_are_owned_and_deterministic():
    first = adapt_prompt("claude-code", "prompt")
    second = adapt_prompt("claude-code", "prompt")
    assert first == second
    assert is_managed(first.content)
    assert first.path_hint == ".claude/CLAUDE.md"
    with pytest.raises(ValueError, match="unsupported"):
        adapt_prompt("unknown", "prompt")
