#!/usr/bin/env python3
"""End-to-end verification of braind against scripts/brain.py client contract."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "braind" / ("braind.exe" if sys.platform == "win32" else "braind")
SURFACE = ROOT / "braind" / ("surface-worker.exe" if sys.platform == "win32" else "surface-worker")
ADDR = os.environ.get("BRAIND_E2E_ADDR", "127.0.0.1:18765")
BASE = f"http://{ADDR}/api/v1"


def wait_health(timeout: float = 15) -> None:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(BASE + "/health", timeout=1) as res:
                body = json.loads(res.read().decode())
                if body.get("status") == "ok":
                    return
                last = body
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(0.1)
    raise RuntimeError(f"braind health not ready: {last}")


def http_json(method: str, path: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as res:
        raw = res.read().decode()
        return json.loads(raw) if raw else {}


def ensure_binaries() -> None:
    if not BIN.exists():
        subprocess.check_call(["go", "build", "-o", str(BIN), "./cmd/braind"], cwd=ROOT / "braind")
    if not SURFACE.exists():
        subprocess.check_call(["go", "build", "-o", str(SURFACE), "./cmd/surface-worker"], cwd=ROOT / "braind")


def assert_orchestrator_events(case_id: str) -> None:
    timeline = http_json("GET", f"/cases/{case_id}/timeline")
    types = [event["type"] for event in timeline.get("events", [])]
    required = [
        "retrieval.completed",
        "task.created",
        "task.completed",
        "proof.materialized",
        "brain.run.finished",
    ]
    missing = [name for name in required if name not in types]
    if missing:
        raise RuntimeError(f"missing events for {case_id}: {missing}; have={types}")
    for event in timeline["events"]:
        if event["type"] != "task.created":
            continue
        skills = event.get("payload", {}).get("task", {}).get("required_skills") or {}
        if not skills:
            raise RuntimeError("task.created missing required_skills")
        for skill_id, digest in skills.items():
            if skill_id.startswith("local."):
                raise RuntimeError(f"fake skill id still in use: {skill_id}")
            if not isinstance(digest, str) or len(digest) != 64:
                raise RuntimeError(f"bad skill digest for {skill_id}: {digest!r}")
            if digest == f"local.{skill_id}":
                raise RuntimeError("fake digest scheme detected")
        break
    else:
        raise RuntimeError("no task.created event")


def poll_run(case_id: str, run_id: str, max_wait: float) -> dict:
    deadline = time.time() + max_wait
    current: dict = {}
    while time.time() < deadline:
        runs = http_json("GET", f"/cases/{case_id}/runs").get("runs", [])
        current = next((item for item in runs if item.get("run_id") == run_id), current)
        if current.get("status") in {"succeeded", "failed", "cancelled", "unavailable"}:
            return current
        time.sleep(0.25)
    raise RuntimeError(f"run did not finish: {current}")


def main() -> int:
    ensure_binaries()
    proc = subprocess.Popen(
        [str(BIN), "serve", "--root", str(ROOT), "--addr", ADDR],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    try:
        wait_health()
        stamp = time.time_ns()
        env = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join(filter(None, [str(ROOT), os.environ.get("PYTHONPATH", "")])),
        }

        # doctor (engine-aware; may still print python if config not flipped — non-fatal)
        doctor = subprocess.run([sys.executable, str(ROOT / "scripts" / "brain.py"), "doctor"], cwd=str(ROOT), env=env, check=False)
        print(f"doctor exit={doctor.returncode}")

        # orchestrator via HTTP (unique names)
        orch_name = f"braind-e2e-orch-{stamp}"
        created = http_json(
            "POST",
            "/cases",
            {
                "target_url": "https://e2e-script.example",
                "name": orch_name,
                "objective": {"text": "e2e", "success_conditions": [{"id": "proof-chain"}]},
            },
        )
        case_id = created["case_id"]
        started = http_json(
            "POST",
            f"/cases/{case_id}/commands/start",
            {
                "idempotency_key": f"e2e-orch-{stamp}",
                "adapter": "orchestrator",
                "expected_revision": created["revision"],
            },
        )
        run = poll_run(case_id, started["run"]["run_id"], 30)
        if run.get("status") != "succeeded":
            raise RuntimeError(f"orchestrator failed: {run}")
        assert_orchestrator_events(case_id)
        print("orchestrator OK", case_id, run.get("metadata", {}).get("decision"))

        # synthetic
        syn_name = f"braind-e2e-syn-{stamp}"
        created = http_json("POST", "/cases", {"target_url": "https://e2e-script.example/s", "name": syn_name})
        case_id = created["case_id"]
        started = http_json(
            "POST",
            f"/cases/{case_id}/commands/start",
            {
                "idempotency_key": f"e2e-syn-{stamp}",
                "adapter": "synthetic",
                "expected_revision": created["revision"],
            },
        )
        run = poll_run(case_id, started["run"]["run_id"], 15)
        if run.get("status") != "succeeded":
            raise RuntimeError(f"synthetic failed: {run}")
        print("synthetic OK", case_id)

        # brain.py client path with unique name
        cli_name = f"braind-e2e-cli-{stamp}"
        cli = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "brain.py"),
                "--base-url",
                BASE,
                "--json",
                "run",
                "https://e2e-cli.example",
                "--name",
                cli_name,
                "--adapter",
                "orchestrator",
                "--max-wait",
                "30",
            ],
            cwd=str(ROOT),
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        print(cli.stdout)
        if cli.returncode != 0:
            print(cli.stderr, file=sys.stderr)
            return cli.returncode
        body = json.loads(cli.stdout.strip().splitlines()[-1])
        if body.get("run", {}).get("status") != "succeeded":
            raise RuntimeError(f"cli run failed: {body}")
        assert_orchestrator_events(body["case_id"])

        print("E2E_OK")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"E2E_FAIL: {exc}", file=sys.stderr)
        return 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
