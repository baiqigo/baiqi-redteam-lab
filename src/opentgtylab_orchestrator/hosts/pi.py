"""Drive Pi's official JSONL RPC mode as the default supervisor host."""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from queue import Empty, Queue
from typing import Any, Iterator


class PiRPCError(RuntimeError):
    pass


@dataclass(frozen=True)
class PiEvent:
    payload: dict[str, Any]

    @property
    def type(self) -> str:
        return str(self.payload.get("type", ""))


class PiHostAdapter:
    """Minimal process adapter for `pi --mode rpc`.

    Pi owns the interactive/model host. OpenTgtyLab owns case state, planning
    contracts, worker routing, and durable execution.
    """

    def __init__(
        self,
        repo_root: Path,
        command: tuple[str, ...] = ("pi", "--mode", "rpc"),
        provider: str | None = None,
        model: str | None = None,
        session_dir: Path | None = None,
    ) -> None:
        self.repo_root = Path(repo_root).resolve()
        argv = list(command)
        executable = shutil.which(argv[0])
        if executable:
            argv[0] = executable
        if provider:
            argv.extend(("--provider", provider))
        if model:
            argv.extend(("--model", model))
        if session_dir:
            argv.extend(("--session-dir", str(Path(session_dir).resolve())))
        self.argv = tuple(argv)
        self._process: subprocess.Popen[str] | None = None
        self._events: Queue[dict[str, Any]] = Queue()
        self._reader: threading.Thread | None = None

    def start(self) -> None:
        if self._process is not None:
            return
        try:
            self._process = subprocess.Popen(
                self.argv,
                cwd=self.repo_root,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                bufsize=1,
            )
        except OSError as exc:
            raise PiRPCError(f"failed to start Pi RPC host: {exc}") from exc
        self._reader = threading.Thread(target=self._read_stdout, daemon=True)
        self._reader.start()

    def _read_stdout(self) -> None:
        assert self._process is not None and self._process.stdout is not None
        for raw in self._process.stdout:
            line = raw[:-1] if raw.endswith("\n") else raw
            if line.endswith("\r"):
                line = line[:-1]
            if not line:
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                self._events.put({"type": "protocol_error", "raw": line})
                continue
            self._events.put(value)

    def send(self, command: dict[str, Any]) -> None:
        if self._process is None:
            self.start()
        assert self._process is not None and self._process.stdin is not None
        if self._process.poll() is not None:
            raise PiRPCError(f"Pi RPC host exited with code {self._process.returncode}")
        self._process.stdin.write(json.dumps(command, ensure_ascii=False, separators=(",", ":")) + "\n")
        self._process.stdin.flush()

    def prompt(self, text: str, request_id: str) -> None:
        self.send({"type": "prompt", "message": text, "id": request_id})

    def events(self, timeout: float = 0.1) -> Iterator[PiEvent]:
        while True:
            if self._process is not None and self._process.poll() is not None and self._events.empty():
                break
            try:
                yield PiEvent(self._events.get(timeout=timeout))
            except Empty:
                break

    def close(self) -> None:
        if self._process is None:
            return
        if self._process.poll() is None:
            self.send({"type": "abort", "id": "shutdown"})
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None
