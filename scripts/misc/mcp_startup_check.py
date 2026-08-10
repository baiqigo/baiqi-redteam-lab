#!/usr/bin/env python3
"""Probe the workspace MCP launchers with one real JSON-RPC initialize call.

This is intentionally independent of Codex.  It catches path/venv/startup
regressions before an agent session is opened.  The command emits JSON only on
stdout so it can be used from CI; child diagnostics stay in the result's
truncated stderr field.
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / "scripts" / "misc" / "mcp_stdio_launcher.py"
DEFAULT_SERVERS = ("hunter", "kali", "burp", "chrome")


def _reader(stream: Any, output: queue.Queue[str | None]) -> None:
    try:
        first = stream.readline()
        if not first:
            output.put(None)
            return
        if first.lower().startswith("content-length:"):
            length = int(first.split(":", 1)[1].strip())
            while True:
                header = stream.readline()
                if not header or not header.strip():
                    break
            body = stream.read(length)
            output.put(body if body else None)
            return
        output.put(first)
    except Exception as exc:  # pragma: no cover - platform pipe edge case
        output.put(f"__reader_error__:{exc}")


def _close_process_tree(process: subprocess.Popen[str], server: str) -> str:
    """Close a probe process without leaving its MCP child behind.

    The Burp and Chrome launchers are Python wrappers around Node gateways.
    Calling ``Popen.terminate()`` on Windows only terminates the wrapper and
    can leave the gateway alive.  Closing the wrapper's stdin also triggers a
    known libuv assertion in some gateway builds, so Windows probes use
    ``taskkill /T`` directly.  On POSIX, EOF remains the normal MCP shutdown
    path and is given a short grace period before falling back to termination.
    """
    if process.poll() is not None:
        return "already-exited"

    # Node gateway processes need a hard tree stop on Windows; the Python
    # Hunter/Kali servers can shut down cleanly on stdin EOF.
    if not (os.name == "nt" and server in {"burp", "chrome"}) and process.stdin and not process.stdin.closed:
        try:
            process.stdin.close()
        except OSError:
            pass

    try:
        process.wait(timeout=1.5)
        return "graceful-eof"
    except subprocess.TimeoutExpired:
        pass

    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except OSError:
                pass
            process.wait(timeout=2)
        return "forced-tree-stop"

    try:
        process.terminate()
    except OSError:
        pass
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
        except OSError:
            pass
        process.wait(timeout=2)
    return "forced-stop"


def probe(server: str, timeout: float) -> dict[str, Any]:
    env = os.environ.copy()
    env["OPEN_TGTYLAB_ROOT"] = str(ROOT)
    if server == "burp":
        env.setdefault("BURP_MCP_SSE_URL", "http://127.0.0.1:9876")
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "mcp_startup_check", "version": "1"},
        },
    }
    started = time.perf_counter()
    process = subprocess.Popen(
        [sys.executable, str(LAUNCHER), server],
        cwd=ROOT,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    assert process.stdin is not None
    assert process.stdout is not None
    assert process.stderr is not None
    process.stdin.write(json.dumps(request, separators=(",", ":")) + "\n")
    process.stdin.flush()

    lines: queue.Queue[str | None] = queue.Queue()
    thread = threading.Thread(target=_reader, args=(process.stdout, lines), daemon=True)
    thread.start()
    try:
        line = lines.get(timeout=timeout)
    except queue.Empty:
        line = None
    shutdown = _close_process_tree(process, server)
    stderr = process.stderr.read()
    result: dict[str, Any] = {
        "server": server,
        "ok": False,
        "returncode": process.returncode,
        "shutdown": shutdown,
        "elapsed_sec": round(time.perf_counter() - started, 3),
    }
    if line and not line.startswith("__reader_error__:"):
        try:
            response = json.loads(line)
            result["ok"] = bool(response.get("result", {}).get("serverInfo")) and "error" not in response
            result["server_info"] = response.get("result", {}).get("serverInfo")
        except json.JSONDecodeError as exc:
            result["parse_error"] = str(exc)
            result["stdout_prefix"] = line[:300]
    elif line:
        result["reader_error"] = line
    else:
        result["error"] = "initialize response timeout or empty stdout"
    if stderr.strip():
        result["stderr"] = stderr.strip()[:500]
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("servers", nargs="*", default=None, choices=DEFAULT_SERVERS)
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args(argv)
    servers = args.servers or list(DEFAULT_SERVERS)
    results = [probe(server, args.timeout) for server in servers]
    print(json.dumps({"root": str(ROOT), "results": results}, ensure_ascii=False, indent=2))
    return 0 if all(item["ok"] for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
