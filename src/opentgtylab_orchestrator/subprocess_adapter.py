"""Execute a registered CLI worker using the strict JSONL protocol."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .contracts import WorkerResult, WorkerTask
from .worker_protocol import parse_worker_jsonl


@dataclass(frozen=True)
class SubprocessWorker:
    worker_id: str
    capabilities: tuple[str, ...]
    command: tuple[str, ...]
    cli: str = "generic"
    cwd: Path | None = None
    timeout_seconds: int = 300

    def execute(self, task: WorkerTask) -> WorkerResult:
        completed = subprocess.run(
            self.command,
            cwd=self.cwd,
            input=json.dumps(task.to_dict(), ensure_ascii=False, sort_keys=True) + "\n",
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=min(task.timeout_seconds, self.timeout_seconds),
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(f"worker {self.worker_id} exited {completed.returncode}: {completed.stderr[-1000:]}")
        _, result = parse_worker_jsonl(completed.stdout.splitlines())
        result.validate_against(task)
        if result.worker_id != self.worker_id:
            raise ValueError("worker result identity mismatch")
        return result
