from __future__ import annotations

import asyncio
import os
import sys
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
for path in (ROOT, SRC):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from opentgtylab_orchestrator import BrainControlPlane, CaseBlackboard, LocalSupervisor, WorkerRegistry
from opentgtylab_orchestrator.runtime import build_adapter_registry, load_runtime_manifest
from opentgtylab_orchestrator.contracts import WorkerResult, WorkerTask
from opentgtylab_skills import SkillRegistry

from brain_backend.app.domain import Capability, CaseRepository, RunRecord, RunStatus, StatusProvenance


class _LocalMappingWorker:
    """Deterministic local mapper used when external recon adapters are unavailable."""

    worker_id = "local-mapper@1"
    capabilities = ("web.recon.surface",)
    cli = "generic"

    def execute(self, task: WorkerTask) -> WorkerResult:
        from brain_backend.app.domain.models import utc_now
        scope = task.input.get("scope", {})
        targets = scope.get("targets", []) if isinstance(scope, dict) else []
        observations = tuple({"observation_id": f"target-{index}", "kind": "declared_target", "value": str(target), "source": "case.scope"} for index, target in enumerate(targets, 1))
        now = utc_now()
        return WorkerResult(
            run_id=f"run-{task.task_id}", task_id=task.task_id, task_key=task.task_key,
            worker_id=self.worker_id, case_revision=task.case_revision,
            case_state_hash=task.case_state_hash, scope_snapshot_hash=task.scope_snapshot_hash,
            skill_digests=task.required_skills, status="ok",
            summary="Declared scope normalized into the local asset map",
            identity_group=task.identity.group_id, map_revision=task.map_revision,
            scope_revision=task.scope_revision, lease_id=task.lease.lease_id if task.lease else "",
            observations=observations, started_at=now, finished_at=now,
        )


class _CaseKnowledgeRetriever:
    def retrieve(self, state: dict[str, Any]) -> dict[str, Any]:
        from opentgtylab_orchestrator.contracts import sha256_value
        completed = set(state.get("blackboard", {}).get("completed_capabilities", []))
        body = {"case_id": state.get("slug", ""), "map_revision": state.get("map_revision", ""), "scope_revision": state.get("scope_revision", ""), "completed": sorted(completed), "source": "case-local"}
        return {**body, "knowledge_completed": True, "knowledge_source": "case-local", "knowledge_hash": sha256_value(body), "advisory": True, "next_capabilities": []}


def _production_orchestrator(case_dir: Path) -> LocalSupervisor:
    control = BrainControlPlane(case_dir)
    state = control.blackboard.load()
    if not state.get("scope_revision"):
        control.revise_scope(state.get("scope", {}))
    asset_map = control.open_map()
    if not asset_map.assets:
        for target in control.blackboard.load().get("scope", {}).get("targets", []):
            asset_map.add_url(str(target), "case.scope", in_scope=True)
        control.persist_map(asset_map, freeze=True)
    skills = SkillRegistry.load(ROOT / "skills-src")
    registry = WorkerRegistry(skills)
    registry.register(_LocalMappingWorker())
    return LocalSupervisor(control.blackboard, registry, _CaseKnowledgeRetriever(), max_rounds=4, max_concurrency=2)


class RuntimeSupervisor:
    """Owns the only statuses labelled native_runtime in the dashboard."""

    def __init__(self, repository: CaseRepository):
        self.repository = repository
        self.runs: dict[str, RunRecord] = {}
        self.processes: dict[str, asyncio.subprocess.Process] = {}
        self._watchers: dict[str, asyncio.Task[None]] = {}
        self._recover_runs()

    def _recover_runs(self) -> None:
        for case in self.repository.list_cases():
            for event in self.repository.events_after(case["case_id"]):
                if not event["type"].startswith("brain.run."):
                    continue
                payload = event.get("payload", {}).get("run")
                if not payload:
                    continue
                run = RunRecord(**payload)
                run.status = RunStatus(payload["status"])
                run.provenance = StatusProvenance(payload["provenance"])
                if run.status in {RunStatus.QUEUED, RunStatus.RUNNING}:
                    run.status = RunStatus.UNAVAILABLE
                    run.provenance = StatusProvenance.STALE
                    run.message = "Recovered after backend restart; execution is no longer attached"
                self.runs[run.run_id] = run

    def find_by_idempotency(self, case_id: str, idempotency_key: str) -> RunRecord | None:
        return next((run for run in self.runs.values() if run.case_id == case_id and run.metadata.get("idempotency_key") == idempotency_key), None)

    def capabilities(self) -> list[Capability]:
        hunter = self.repository.repo_root / ".agents" / "skills" / "hunter" / "mcp_server.py"
        manifest_path = self.repository.repo_root / "config" / "brain-runtime.json"
        adapter_capabilities: list[Capability] = []
        if manifest_path.exists():
            manifest = load_runtime_manifest(manifest_path)
            for item in build_adapter_registry(manifest).statuses():
                status = "ready" if item.state == "ready" else "unavailable"
                provenance = StatusProvenance.NATIVE_RUNTIME if item.state == "ready" else StatusProvenance.EXTERNAL_UNAVAILABLE
                adapter_capabilities.append(Capability(f"adapter:{item.adapter_id}", f"{item.adapter_id.upper()} adapter", status, item.reason, provenance))
        return [
            Capability("synthetic", "Synthetic local worker", "ready", "Built-in supervised demo worker", StatusProvenance.NATIVE_RUNTIME),
            Capability("orchestrator", "Professional Brain workflow", "ready", "Map-first event-sourced control plane with knowledge, scope, identity, merge, and terminal gates", StatusProvenance.NATIVE_RUNTIME),
            Capability("hunter", "Hunter external host", "ready" if hunter.exists() else "unavailable", str(hunter) if hunter.exists() else "Install Hunter under ~/.agents/skills/hunter", StatusProvenance.NATIVE_RUNTIME if hunter.exists() else StatusProvenance.EXTERNAL_UNAVAILABLE),
            Capability("workflow-host", "Claude workflow host", "deferred", "Requires an explicit workflow host adapter", StatusProvenance.EXTERNAL_UNAVAILABLE),
            Capability("jshook", "JSReverser task reader", "deferred", "Read adapter is planned; no dashboard runner is bundled", StatusProvenance.EXTERNAL_UNAVAILABLE),
            *adapter_capabilities,
        ]

    def list_runs(self, case_id: str) -> list[dict[str, Any]]:
        return [run.to_dict() for run in self.runs.values() if run.case_id == case_id]

    async def start(self, case_id: str, adapter: str = "synthetic", idempotency_key: str | None = None) -> RunRecord:
        existing = self.find_by_idempotency(case_id, idempotency_key) if idempotency_key else None
        if existing:
            return existing
        active = [run for run in self.runs.values() if run.case_id == case_id and run.status == RunStatus.RUNNING]
        if active:
            return active[0]
        if adapter == "orchestrator":
            run = self._new_run(case_id, adapter, RunStatus.QUEUED, StatusProvenance.NATIVE_RUNTIME, "Starting professional Brain workflow")
            if idempotency_key:
                run.metadata["idempotency_key"] = idempotency_key
            self._persist(run, "brain.run.queued")
            run.status = RunStatus.RUNNING
            run.started_at = run.heartbeat_at = self._now()
            run.message = "Map-first Brain control plane is running"
            self._persist(run, "brain.run.started")
            worker = asyncio.create_task(self._run_orchestrator(run))
            self._watchers[run.run_id] = worker
            worker.add_done_callback(lambda _: self._watchers.pop(run.run_id, None))
            return run
        if adapter != "synthetic":
            run = self._new_run(case_id, adapter, RunStatus.UNAVAILABLE, StatusProvenance.EXTERNAL_UNAVAILABLE, f"{adapter} adapter is not configured")
            if idempotency_key:
                run.metadata["idempotency_key"] = idempotency_key
            self._persist(run, "brain.run.deferred")
            return run
        run = self._new_run(case_id, adapter, RunStatus.QUEUED, StatusProvenance.NATIVE_RUNTIME, "Starting supervised synthetic worker")
        if idempotency_key:
            run.metadata["idempotency_key"] = idempotency_key
        self._persist(run, "brain.run.queued")
        command = [sys.executable, "-m", "brain_backend.app.runtime.synthetic_worker", "--run-id", run.run_id]
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=str(self.repository.repo_root),
            env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(Path(__file__).resolve().parents[3]), os.environ.get("PYTHONPATH", "")] ))},
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        run.status = RunStatus.RUNNING
        run.started_at = run.heartbeat_at = self._now()
        run.pid = process.pid
        run.message = "Synthetic worker is running"
        self.processes[run.run_id] = process
        self._persist(run, "brain.run.started")
        watcher = asyncio.create_task(self._watch(run, process))
        self._watchers[run.run_id] = watcher
        watcher.add_done_callback(lambda _: self._watchers.pop(run.run_id, None))
        return run

    async def _run_orchestrator(self, run: RunRecord) -> None:
        try:
            result = await asyncio.to_thread(_production_orchestrator(self.repository.case_directory(run.case_id)).run, ["web.recon.surface"])
            result_state = result.state
            run.metadata.update({"decision": result.decision.status, "rounds": result.rounds, "retrieval": result_state.get("retrieval", {}), "completed_capabilities": result_state.get("blackboard", {}).get("completed_capabilities", []), "map_revision": result_state.get("map_revision", ""), "scope_revision": result_state.get("scope_revision", ""), "identity_groups": sorted(result_state.get("identity_groups", {})), "merge_count": len(result_state.get("merge_decisions", [])), "terminal_reason": result.decision.reason})
            run.status = RunStatus.SUCCEEDED if result.decision.status in {"DONE", "EXHAUSTED"} else RunStatus.FAILED
            run.message = f"Orchestrator finished with {result.decision.status}"
        except Exception as exc:
            run.status = RunStatus.FAILED
            run.message = f"Orchestrator failed: {exc}"
        run.ended_at = run.heartbeat_at = self._now()
        self._persist(run, "brain.run.finished")

    async def cancel(self, case_id: str) -> RunRecord | None:
        run = next((item for item in self.runs.values() if item.case_id == case_id and item.status == RunStatus.RUNNING), None)
        if run is None:
            return None
        if run.adapter == "orchestrator":
            run.metadata["cancel_requested"] = True
            watcher = self._watchers.get(run.run_id)
            if watcher:
                watcher.cancel()
                try:
                    await watcher
                except asyncio.CancelledError:
                    pass
            run.status = RunStatus.CANCELLED
            run.ended_at = run.heartbeat_at = self._now()
            run.message = "Orchestrator cancelled"
            self._persist(run, "brain.run.finished")
            return run
        process = self.processes.get(run.run_id)
        if process and process.returncode is None:
            process.terminate()
            run.metadata["cancel_requested"] = True
            run.message = "Cancellation requested"
            self._persist(run, "brain.run.cancelling")
            watcher = self._watchers.get(run.run_id)
            if watcher:
                try:
                    await asyncio.wait_for(asyncio.shield(watcher), timeout=5)
                except asyncio.TimeoutError:
                    if process.returncode is None:
                        process.kill()
                    await watcher
        return run

    def operational_graph(self, case_id: str) -> dict[str, Any]:
        runs = self.list_runs(case_id)
        nodes = [{"id": "master", "label": "Brain Supervisor", "kind": "master", "status": "ready", "provenance": "native_runtime"}]
        edges = []
        for run in runs:
            node_id = f"run:{run['run_id']}"
            nodes.append({"id": node_id, "label": run["worker_id"], "kind": "worker", "status": run["status"], "provenance": run["provenance"], "data": run})
            edges.append({"id": f"master-{node_id}", "source": "master", "target": node_id, "label": run["adapter"]})
        return {"case_id": case_id, "nodes": nodes, "edges": edges}

    def _new_run(self, case_id: str, adapter: str, status: RunStatus, provenance: StatusProvenance, message: str) -> RunRecord:
        return RunRecord(run_id=f"run-{uuid.uuid4().hex[:12]}", case_id=case_id, adapter=adapter, worker_id=f"{adapter}-worker", status=status, provenance=provenance, message=message)

    async def _watch(self, run: RunRecord, process: asyncio.subprocess.Process) -> None:
        assert process.stdout and process.stderr
        async def drain(stream: asyncio.StreamReader, channel: str) -> None:
            while line := await stream.readline():
                text = line.decode("utf-8", "replace").rstrip()
                run.heartbeat_at = self._now()
                self.repository.append(run.case_id, "brain.log.appended", {"run_id": run.run_id, "channel": channel, "message": text, "provenance": "native_runtime"}, actor="brain-supervisor")
        await asyncio.gather(drain(process.stdout, "stdout"), drain(process.stderr, "stderr"))
        code = await process.wait()
        run.return_code = code
        run.ended_at = run.heartbeat_at = self._now()
        run.status = RunStatus.CANCELLED if run.metadata.get("cancel_requested") else RunStatus.SUCCEEDED if code == 0 else RunStatus.FAILED
        run.message = "Worker cancelled" if run.status == RunStatus.CANCELLED else "Worker completed" if code == 0 else f"Worker exited with {code}"
        self._persist(run, "brain.run.finished")
        self.processes.pop(run.run_id, None)

    def _persist(self, run: RunRecord, event_type: str) -> None:
        self.runs[run.run_id] = run
        self.repository.append(run.case_id, event_type, {"run": run.to_dict()}, actor="brain-supervisor")

    @staticmethod
    def _now() -> str:
        from brain_backend.app.domain.models import utc_now
        return utc_now()
