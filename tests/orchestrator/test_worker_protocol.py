from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from opentgtylab_orchestrator.contracts import WorkerProgress, WorkerResult, WorkerTask, sha256_value
from opentgtylab_orchestrator.worker_protocol import encode_message, parse_worker_jsonl


def task() -> WorkerTask:
    return WorkerTask(
        workflow_id="wf-demo",
        round=1,
        capability="web.recon.surface",
        input={"target": "https://lab.local"},
        case_revision=3,
        case_state_hash="a" * 64,
        scope_snapshot_hash="b" * 64,
        required_skills={"web.recon": "c" * 64},
        task_id="task-1",
    )


def result(item: WorkerTask) -> WorkerResult:
    return WorkerResult(
        run_id="run-1",
        task_id=item.task_id,
        task_key=item.task_key,
        worker_id="fixture@1",
        case_revision=item.case_revision,
        case_state_hash=item.case_state_hash,
        scope_snapshot_hash=item.scope_snapshot_hash,
        skill_digests=item.required_skills,
        status="ok",
        summary="surface mapped",
        observations=({"kind": "technology", "value": "fixture"},),
    )


def test_task_key_is_canonical_and_result_validates():
    first = task()
    second = task()
    assert first.task_key == second.task_key
    terminal = result(first)
    terminal.validate_against(first)
    assert terminal.result_hash == sha256_value(terminal.to_dict())


def test_result_rejects_stale_anchor():
    item = task()
    stale = WorkerResult(**{**result(item).__dict__, "case_revision": 2})
    with pytest.raises(ValueError, match="case_revision"):
        stale.validate_against(item)


def test_jsonl_requires_one_terminal_result_and_no_unknown_fields():
    item = task()
    progress = WorkerProgress("run-1", item.task_id, item.task_key, "running", "mapped baseline")
    terminal = result(item)
    parsed_progress, parsed_terminal = parse_worker_jsonl([encode_message(progress), encode_message(terminal)])
    assert len(parsed_progress) == 1
    assert parsed_terminal.result_hash == terminal.result_hash
    with pytest.raises(ValueError, match="more than one"):
        parse_worker_jsonl([encode_message(terminal), encode_message(terminal)])
    with pytest.raises(ValueError, match="no terminal"):
        parse_worker_jsonl([encode_message(progress)])
    with pytest.raises(ValueError, match="unknown WorkerResult fields"):
        parse_worker_jsonl([encode_message(terminal)[:-1] + ',"unexpected":true}'])
