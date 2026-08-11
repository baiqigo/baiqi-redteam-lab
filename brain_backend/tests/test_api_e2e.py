from __future__ import annotations

import time

from fastapi.testclient import TestClient


def test_brain_api_synthetic_run_events_idempotency_and_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("OPEN_TGTYLAB_ROOT", str(tmp_path))
    import brain_backend.app.main as main
    from brain_backend.app.domain import CaseRepository
    from brain_backend.app.runtime import RuntimeSupervisor

    main.REPO_ROOT = tmp_path
    main.repository = CaseRepository(tmp_path)
    main.supervisor = RuntimeSupervisor(main.repository)

    with TestClient(main.app) as client:
        created = client.post("/api/v1/cases", json={"target_url": "https://example.test", "name": "e2e-case"})
        assert created.status_code == 200
        case_id = created.json()["case_id"]
        command = {"idempotency_key": "e2e-start-001", "adapter": "synthetic"}
        started = client.post(f"/api/v1/cases/{case_id}/commands/start", json=command)
        assert started.status_code == 200
        run_id = started.json()["run"]["run_id"]
        duplicate = client.post(f"/api/v1/cases/{case_id}/commands/start", json=command)
        assert duplicate.status_code == 200
        assert duplicate.json()["idempotent"] is True
        assert duplicate.json()["run"]["run_id"] == run_id

        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            current = next(item for item in client.get(f"/api/v1/cases/{case_id}/runs").json()["runs"] if item["run_id"] == run_id)
            if current["status"] == "succeeded":
                break
            time.sleep(0.1)
        assert current["status"] == "succeeded"
        types = {event["type"] for event in client.get(f"/api/v1/cases/{case_id}/timeline").json()["events"]}
        assert {"brain.run.started", "brain.log.appended", "brain.run.finished"}.issubset(types)
        assert client.get("/api/v1/cases/missing/runs").status_code == 404
        assert client.get("/api/v1/cases/missing/timeline").status_code == 404

    recovered = RuntimeSupervisor(CaseRepository(tmp_path)).list_runs("e2e-case")
    assert recovered and recovered[0]["status"] == "succeeded"
    assert recovered[0]["provenance"] == "native_runtime"


def test_brain_api_cancel_waits_for_terminal_status(tmp_path, monkeypatch):
    monkeypatch.setenv("OPEN_TGTYLAB_ROOT", str(tmp_path))
    import brain_backend.app.main as main
    from brain_backend.app.domain import CaseRepository
    from brain_backend.app.runtime import RuntimeSupervisor

    main.REPO_ROOT = tmp_path
    main.repository = CaseRepository(tmp_path)
    main.supervisor = RuntimeSupervisor(main.repository)

    with TestClient(main.app) as client:
        case_id = client.post("/api/v1/cases", json={"target_url": "https://cancel.example", "name": "cancel-case"}).json()["case_id"]
        assert client.post(f"/api/v1/cases/{case_id}/commands/start", json={"idempotency_key": "cancel-start-001"}).status_code == 200
        cancelled = client.post(f"/api/v1/cases/{case_id}/commands/cancel", json={"idempotency_key": "cancel-command-001"})
        assert cancelled.status_code == 200
        assert cancelled.json()["run"]["status"] == "cancelled"


def test_brain_api_orchestrator_runs_professional_map_workflow(tmp_path, monkeypatch):
    monkeypatch.setenv("OPEN_TGTYLAB_ROOT", str(tmp_path))
    import brain_backend.app.main as main
    from brain_backend.app.domain import CaseRepository
    from brain_backend.app.runtime import RuntimeSupervisor

    main.REPO_ROOT = tmp_path
    main.repository = CaseRepository(tmp_path)
    main.supervisor = RuntimeSupervisor(main.repository)
    objective = {"text": "map the declared target", "success_conditions": [{"id": "runtime-proof"}]}

    with TestClient(main.app) as client:
        created = client.post("/api/v1/cases", json={"target_url": "https://orchestrator.example", "name": "orchestrator-case", "objective": objective})
        assert created.status_code == 200
        case_id = created.json()["case_id"]
        started = client.post(f"/api/v1/cases/{case_id}/commands/start", json={"idempotency_key": "orchestrator-start-001", "adapter": "orchestrator"})
        assert started.status_code == 200
        run_id = started.json()["run"]["run_id"]

        deadline = time.monotonic() + 8
        current = None
        while time.monotonic() < deadline:
            current = next(item for item in client.get(f"/api/v1/cases/{case_id}/runs").json()["runs"] if item["run_id"] == run_id)
            if current["status"] in {"succeeded", "failed"}:
                break
            time.sleep(0.1)
        assert current["status"] == "succeeded", current
        assert current["metadata"]["decision"] == "EXHAUSTED"
        assert current["metadata"]["rounds"] == 1
        assert set(current["metadata"]["completed_capabilities"]) == {"web.recon.surface"}
        assert current["metadata"]["map_revision"].startswith("map-")
        assert current["metadata"]["scope_revision"].startswith("scope-")
        assert current["metadata"]["merge_count"] == 1

        state = client.get(f"/api/v1/cases/{case_id}").json()["state"]
        assert state["retrieval"]["advisory"] is True
        assert state["map"]["status"] == "frozen"
        assert state["last_proof_materialization"]["status"] == "EXHAUSTED"
        events = client.get(f"/api/v1/cases/{case_id}/timeline").json()["events"]
        assert {"map.frozen", "task.created", "merge.applied", "blackboard.updated", "retrieval.completed", "proof.materialized"}.issubset({event["type"] for event in events})
        assert "orchestrator" in {item["id"] for item in client.get("/api/v1/capabilities").json()["capabilities"]}
