from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from temporalio.client import Client
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from opentgtylab_orchestrator.temporal.runtime import TemporalCaseRequest, TemporalCaseWorkflow, configure_runner_factory, run_case_supervisor
from tests.e2e.test_supervisor_e2e import create_case, make_runner


def test_temporal_ephemeral_server_runs_durable_case_workflow(tmp_path):
    async def scenario():
        case_dir = tmp_path / "cases" / "fixture-temporal"
        create_case(case_dir)
        configure_runner_factory(make_runner)
        async with await WorkflowEnvironment.start_time_skipping() as environment:
            async with Worker(
                environment.client,
                task_queue="fixture-cases",
                workflows=[TemporalCaseWorkflow],
                activities=[run_case_supervisor],
            ):
                result = await environment.client.execute_workflow(
                    TemporalCaseWorkflow.run,
                    TemporalCaseRequest(str(case_dir), ("web.recon.surface",), 3),
                    id="fixture-temporal-workflow",
                    task_queue="fixture-cases",
                )
        assert result["decision"]["status"] == "DONE"
        assert result["rounds"] == 2
        assert result["revision"] > 1

    asyncio.run(scenario())
