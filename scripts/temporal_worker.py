"""Run a Temporal worker for OpenTgtyLab case workflows."""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from temporalio.client import Client
from temporalio.worker import Worker
from opentgtylab_orchestrator.factory import build_supervisor
from opentgtylab_orchestrator.temporal.runtime import TemporalCaseWorkflow, configure_runner_factory, run_case_supervisor


async def main(address: str, task_queue: str, workers: Path) -> None:
    configure_runner_factory(lambda case_dir, max_rounds: build_supervisor(ROOT, case_dir, max_rounds, workers))
    client = await Client.connect(address)
    worker = Worker(client, task_queue=task_queue, workflows=[TemporalCaseWorkflow], activities=[run_case_supervisor])
    await worker.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--address", default="127.0.0.1:7233")
    parser.add_argument("--task-queue", default="opentgtylab-cases")
    parser.add_argument("--workers", default="config/orchestrator-workers.json")
    args = parser.parse_args()
    asyncio.run(main(args.address, args.task_queue, Path(args.workers).resolve()))
