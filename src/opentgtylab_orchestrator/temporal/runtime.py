"""Temporal workflow and activities for durable supervisor execution."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any, Callable

try:
    from temporalio import activity, workflow
    from temporalio.common import RetryPolicy
    TEMPORAL_AVAILABLE = True
except ImportError:
    activity = workflow = None
    RetryPolicy = None
    TEMPORAL_AVAILABLE = False


@dataclass(frozen=True)
class TemporalCaseRequest:
    case_dir: str
    initial_capabilities: tuple[str, ...]
    max_rounds: int = 4


_RUNNER_FACTORY: Callable[[Path, int], Any] | None = None


def configure_runner_factory(factory: Callable[[Path, int], Any]) -> None:
    global _RUNNER_FACTORY
    _RUNNER_FACTORY = factory


def _run_request(request: TemporalCaseRequest) -> dict[str, Any]:
    if _RUNNER_FACTORY is None:
        raise RuntimeError("Temporal supervisor runner factory is not configured")
    runner = _RUNNER_FACTORY(Path(request.case_dir), request.max_rounds)
    result = runner.run(list(request.initial_capabilities))
    return {
        "decision": asdict(result.decision),
        "rounds": result.rounds,
        "workflow_id": result.state.get("workflow_id", ""),
        "revision": len((Path(request.case_dir) / "workflow.events.jsonl").read_text(encoding="utf-8").splitlines()),
    }


if TEMPORAL_AVAILABLE:
    @activity.defn(name="run_case_supervisor")
    async def run_case_supervisor(request: TemporalCaseRequest) -> dict[str, Any]:
        activity.heartbeat({"case_dir": request.case_dir})
        return _run_request(request)


    @workflow.defn(name="OpenTgtyLabCaseWorkflow", sandboxed=False)
    class TemporalCaseWorkflow:
        @workflow.run
        async def run(self, request: TemporalCaseRequest) -> dict[str, Any]:
            return await workflow.execute_activity(
                run_case_supervisor,
                request,
                start_to_close_timeout=timedelta(hours=2),
                heartbeat_timeout=timedelta(minutes=2),
                retry_policy=RetryPolicy(maximum_attempts=3),
            )
else:
    class TemporalCaseWorkflow:
        async def run(self, request: TemporalCaseRequest) -> dict[str, Any]:
            return _run_request(request)
