from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import brain


def test_cli_help_exposes_lifecycle_commands(capsys):
    try:
        brain.main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0
    output = capsys.readouterr().out
    assert all(command in output for command in ("create", "start", "status", "events", "cancel", "run"))


def test_cli_run_uses_create_start_poll_order(monkeypatch, capsys):
    calls = []

    class FakeClient:
        def create(self, args):
            calls.append("create")
            return {"case_id": "case-1", "revision": 2}

        def start(self, case_id, args):
            calls.append(("start", case_id, args.adapter))
            return {"run": {"run_id": "run-1", "status": "running", "adapter": args.adapter}}

        def status(self, case_id, view):
            calls.append(("status", case_id, view))
            return {"runs": [{"run_id": "run-1", "status": "succeeded", "adapter": "orchestrator"}]}

    monkeypatch.setattr(brain, "BrainClient", lambda *args: FakeClient())
    result = brain.main(["--json", "run", "https://example.test", "--adapter", "orchestrator", "--poll-interval", "0"])
    assert result == 0
    assert calls == ["create", ("start", "case-1", "orchestrator"), ("status", "case-1", "runs")]
    assert json.loads(capsys.readouterr().out)["run"]["status"] == "succeeded"


def test_sse_parser_handles_json_event(monkeypatch):
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def __iter__(self): return iter([b"id: 4\n", b"event: update\n", b"data: {\"status\":\"ok\"}\n", b"\n"])

    monkeypatch.setattr(brain.urllib.request, "urlopen", lambda request, timeout: Response())
    client = brain.BrainClient("http://127.0.0.1:8765/api/v1")
    assert list(client.events("case-1", 3)) == [{"id": "4", "event": "update", "data": {"status": "ok"}}]
