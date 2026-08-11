from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DEFAULT_API = "http://127.0.0.1:8765/api/v1"
TERMINAL = {"succeeded", "completed", "failed", "cancelled", "unavailable", "exhausted"}


class CliError(Exception):
    def __init__(self, message: str, code: int = 2):
        super().__init__(message)
        self.code = code


class BrainClient:
    def __init__(self, base_url: str, token: str = "", timeout: float = 30):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> Any:
        body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode()
        request = urllib.request.Request(self.base_url + path, data=body, method=method)
        request.add_header("Content-Type", "application/json")
        if self.token:
            request.add_header("Authorization", f"Bearer {self.token}")
        for key, value in (headers or {}).items():
            request.add_header(key, value)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            if 500 <= exc.code:
                raise CliError(f"server error: HTTP {exc.code}", 4) from exc
            detail = exc.read().decode("utf-8", "replace")
            raise CliError(f"request rejected: HTTP {exc.code} {detail[:500]}", 2) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise CliError(f"connection failed: {exc}", 3) from exc

    def create(self, args: argparse.Namespace) -> dict[str, Any]:
        objective = {"text": args.objective, "success_conditions": [{"id": "proof-chain"}]} if args.objective else None
        payload: dict[str, Any] = {"target_url": args.url, "name": args.name, "scope": args.scope or [args.url], "policy_mode": args.policy, "lane": args.lane}
        if objective:
            payload["objective"] = objective
        return self.request("POST", "/cases", payload)

    def start(self, case_id: str, args: argparse.Namespace) -> dict[str, Any]:
        snapshot = self.request("GET", f"/cases/{case_id}")
        payload = {"expected_revision": args.expected_revision if args.expected_revision is not None else snapshot["revision"], "idempotency_key": args.idempotency_key or uuid.uuid4().hex, "adapter": args.adapter}
        return self.request("POST", f"/cases/{case_id}/commands/start", payload)

    def status(self, case_id: str, view: str) -> Any:
        if view == "runs":
            return self.request("GET", f"/cases/{case_id}/runs")
        if view == "timeline":
            return self.request("GET", f"/cases/{case_id}/timeline")
        return self.request("GET", f"/cases/{case_id}")

    def cancel(self, case_id: str, args: argparse.Namespace) -> dict[str, Any]:
        return self.request("POST", f"/cases/{case_id}/commands/cancel", {"idempotency_key": args.idempotency_key or uuid.uuid4().hex, "adapter": args.adapter})

    def events(self, case_id: str, cursor: int = 0) -> Iterator[dict[str, Any]]:
        request = urllib.request.Request(self.base_url + f"/cases/{case_id}/events", headers={"Accept": "text/event-stream", "Last-Event-ID": str(cursor)})
        if self.token:
            request.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                event: dict[str, Any] = {}
                data: list[str] = []
                for raw in response:
                    line = raw.decode("utf-8", "replace").rstrip("\r\n")
                    if not line:
                        if data:
                            value = "\n".join(data)
                            try:
                                value = json.loads(value)
                            except json.JSONDecodeError:
                                pass
                            event["data"] = value
                            yield event
                        event, data = {}, []
                    elif line.startswith(":"):
                        continue
                    elif line.startswith("id:"):
                        event["id"] = line[3:].strip()
                    elif line.startswith("event:"):
                        event["event"] = line[6:].strip()
                    elif line.startswith("data:"):
                        data.append(line[5:].lstrip())
        except (urllib.error.URLError, TimeoutError) as exc:
            raise CliError(f"event stream failed: {exc}", 3) from exc


def output(value: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(value, ensure_ascii=False, sort_keys=True))
    elif isinstance(value, dict) and ("event" in value or "data" in value):
        prefix = f"{value.get('id', '-')} {value.get('event', 'message')}"
        print(f"{prefix} {json.dumps(value.get('data'), ensure_ascii=False, sort_keys=True)}")
    elif isinstance(value, dict):
        for key in ("case_id", "run_id", "adapter", "status", "provenance", "revision", "message"):
            if key in value:
                print(f"{key}={value[key]}")
        if "run" in value:
            output(value["run"], False)
        elif "runs" in value:
            for run in value["runs"]:
                output(run, False)
    else:
        print(value)


def run(command: list[str]) -> int:
    return subprocess.call(command, cwd=ROOT)


def _runtime_config() -> dict[str, Any]:
    path = ROOT / "config" / "brain-runtime.json"
    if not path.exists():
        return {"engine": "python"}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"engine": "python"}


def _go_binary(config: dict[str, Any]) -> Path:
    raw = str(config.get("go_binary") or "braind/braind.exe")
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    if candidate.exists():
        return candidate
    # fall back to module-relative default build output
    alt = ROOT / "braind" / ("braind.exe" if sys.platform == "win32" else "braind")
    return alt if alt.exists() else candidate


def doctor() -> int:
    config = _runtime_config()
    engine = str(config.get("engine") or "python").lower()
    print("baiqi-redteam-lab Brain capability report")
    print(f"  repository: {ROOT}")
    print(f"  engine: {engine}")
    if engine == "go":
        binary = _go_binary(config)
        print(f"  go_binary: {binary}")
        if not binary.exists():
            print("  status: missing go binary — build with: cd braind && go build -o braind.exe ./cmd/braind")
            return 1
        return run([str(binary), "doctor", "--root", str(ROOT)])
    from brain_backend.app.domain import CaseRepository
    from brain_backend.app.runtime import RuntimeSupervisor
    print(f"  python: {sys.version.split()[0]}")
    for capability in RuntimeSupervisor(CaseRepository(ROOT)).capabilities():
        print(f"  {capability.id:16} {capability.status:12} {capability.detail}")
    return 0


def serve(args: argparse.Namespace) -> int:
    config = _runtime_config()
    engine = str(getattr(args, "engine", None) or config.get("engine") or "python").lower()
    if engine == "go":
        binary = _go_binary(config)
        if not binary.exists():
            raise CliError(f"go binary not found: {binary} (build braind first)", 1)
        addr = f"{args.host}:{args.port}"
        return run([str(binary), "serve", "--root", str(ROOT), "--addr", addr])
    return run([sys.executable, "-m", "uvicorn", "brain_backend.app.main:app", "--host", args.host, "--port", str(args.port), "--reload"])


def create_case_legacy(args: argparse.Namespace) -> int:
    from brain_backend.app.domain import CaseRepository
    snapshot = CaseRepository(ROOT).create(target_url=args.url, name=args.name, scope=args.scope or [args.url], policy_mode=args.policy, lane=args.lane)
    print(snapshot["case_id"])
    return 0


def client_for(args: argparse.Namespace) -> BrainClient:
    return BrainClient(args.base_url or os.environ.get("BRAIN_BASE_URL", DEFAULT_API), args.token or os.environ.get("BRAIN_TOKEN", ""), args.timeout)


def execute(args: argparse.Namespace) -> int:
    client = client_for(args)
    if args.command == "create":
        result = client.create(args); output(result, args.json); return 0
    if args.command == "start":
        result = client.start(args.case_id, args); output(result, args.json); return 0
    if args.command == "status":
        output(client.status(args.case_id, args.view), args.json); return 0
    if args.command == "events":
        if not args.follow:
            result = client.status(args.case_id, "timeline")["events"]
            for event in result:
                if event.get("revision", 0) > args.cursor:
                    output({"id": str(event["revision"]), "event": event["type"], "data": event}, args.json)
            return 0
        for event in client.events(args.case_id, args.cursor):
            output(event, True if args.json else False)
        return 0
    if args.command == "cancel":
        result = client.cancel(args.case_id, args); output(result, args.json); return 0
    if args.command == "run":
        created = client.create(args)
        case_id = created["case_id"]
        start_args = argparse.Namespace(expected_revision=created["revision"], idempotency_key=args.idempotency_key or uuid.uuid4().hex, adapter=args.adapter)
        started = client.start(case_id, start_args)
        run_id = started["run"]["run_id"]
        deadline = time.monotonic() + args.max_wait
        current = started["run"]
        while current["status"] not in TERMINAL and time.monotonic() < deadline:
            time.sleep(args.poll_interval)
            runs = client.status(case_id, "runs")["runs"]
            current = next((item for item in runs if item["run_id"] == run_id), current)
        result = {"case_id": case_id, "run": current}
        output(result, args.json)
        return 0 if current["status"] in {"succeeded", "completed"} else 1 if current["status"] in TERMINAL else 3
    raise CliError(f"unknown command: {args.command}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="baiqi-redteam-lab Brain local control plane")
    parser.add_argument("--base-url")
    parser.add_argument("--token")
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--json", action="store_true")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("doctor", help="show actual local runtime capabilities")
    serve_parser = subcommands.add_parser("serve", help="start the Brain control plane (python FastAPI or go braind)")
    serve_parser.add_argument("--host", default="127.0.0.1"); serve_parser.add_argument("--port", default=8765, type=int)
    serve_parser.add_argument("--engine", choices=["python", "go"], help="override config/brain-runtime.json engine")
    legacy = subcommands.add_parser("create-case", help="create a durable case locally (legacy)")
    legacy.add_argument("url"); legacy.add_argument("--name"); legacy.add_argument("--scope", action="append"); legacy.add_argument("--policy", choices=["interactive", "guided", "autopilot"], default="guided"); legacy.add_argument("--lane", default="web")
    def case_args(command: str):
        p = subcommands.add_parser(command); p.add_argument("case_id"); return p
    create = subcommands.add_parser("create"); create.add_argument("url"); create.add_argument("--name"); create.add_argument("--scope", action="append"); create.add_argument("--policy", choices=["interactive", "guided", "autopilot"], default="guided"); create.add_argument("--lane", default="web"); create.add_argument("--objective")
    start = case_args("start"); start.add_argument("--adapter", default="synthetic"); start.add_argument("--expected-revision", type=int); start.add_argument("--idempotency-key")
    status = case_args("status"); status.add_argument("--view", choices=["snapshot", "runs", "timeline"], default="snapshot")
    events = case_args("events"); events.add_argument("--cursor", type=int, default=0); events.add_argument("--follow", action="store_true")
    cancel = case_args("cancel"); cancel.add_argument("--adapter", default="synthetic"); cancel.add_argument("--idempotency-key")
    run_parser = subcommands.add_parser("run"); run_parser.add_argument("url"); run_parser.add_argument("--name"); run_parser.add_argument("--scope", action="append"); run_parser.add_argument("--policy", choices=["interactive", "guided", "autopilot"], default="guided"); run_parser.add_argument("--lane", default="web"); run_parser.add_argument("--objective"); run_parser.add_argument("--adapter", default="orchestrator"); run_parser.add_argument("--idempotency-key"); run_parser.add_argument("--poll-interval", type=float, default=0.25); run_parser.add_argument("--max-wait", type=float, default=60)
    args = parser.parse_args(argv)
    os.environ.setdefault("OPEN_TGTYLAB_ROOT", str(ROOT))
    try:
        if args.command == "doctor": return doctor()
        if args.command == "serve": return serve(args)
        if args.command == "create-case": return create_case_legacy(args)
        return execute(args)
    except KeyboardInterrupt:
        return 130
    except CliError as exc:
        print(json.dumps({"error_type": "cli", "message": str(exc)}), file=sys.stderr) if args.json else print(str(exc), file=sys.stderr)
        return exc.code


if __name__ == "__main__":
    raise SystemExit(main())
