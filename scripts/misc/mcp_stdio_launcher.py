#!/usr/bin/env python3
"""Portable stdio launchers for the workspace MCP servers.

The committed MCP configuration deliberately contains only portable argv.  This
launcher resolves host-specific paths at runtime, prefers already-created
virtual environments, and keeps optional integrations (such as Burp) from
preventing the rest of Codex from starting when the external service is down.

All diagnostics go to stderr.  stdout is reserved for MCP JSON-RPC traffic.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, BinaryIO, Iterator


BURP_DEFAULT_URL = "http://127.0.0.1:9876"
BURP_PROBE_TIMEOUT = 1.5
CHROME_DEFAULT_URL = "http://127.0.0.1:12306/mcp"
CHROME_DEFAULT_PING_URL = "http://127.0.0.1:12306/ping"
CHROME_PROBE_TIMEOUT = 1.5
CHROME_START_TIMEOUT = 15.0
MCP_FALLBACK_PROTOCOL = "2024-11-05"


def _home() -> Path:
    """Return the user's home directory on Windows, macOS, and Linux."""
    return Path.home().resolve()


def _first_executable(candidates: list[str | Path]) -> str | None:
    for candidate in candidates:
        value = str(candidate)
        if Path(value).is_file():
            return value
        resolved = shutil.which(value)
        if resolved:
            return resolved
    return None


def _workspace_marker(path: Path) -> bool:
    return (
        path.is_dir()
        and (path / "AI-USAGE.md").is_file()
        and (path / "scripts" / "misc" / "mcp_stdio_launcher.py").is_file()
    )


def _workspace_root() -> Path:
    """Resolve the repository even when Codex starts the child elsewhere.

    ``OPEN_TGTYLAB_ROOT=.`` is intentionally used by the committed config.  A
    relative value is therefore trusted only when it resolves to this
    repository; otherwise the launcher location is the reliable fallback.
    """
    source_root = Path(__file__).resolve().parents[2]
    configured = os.environ.get("OPEN_TGTYLAB_ROOT", "").strip()

    if configured and "${" not in configured:
        candidate = Path(configured).expanduser()
        if candidate.is_absolute():
            if candidate.is_dir():
                return candidate.resolve()
        else:
            for base in (Path.cwd(), source_root):
                relative_candidate = (base / candidate).resolve()
                if _workspace_marker(relative_candidate):
                    return relative_candidate

    if _workspace_marker(source_root):
        return source_root
    return Path.cwd().resolve()


def _venv_python(project: Path) -> str | None:
    return _first_executable(
        [
            project / ".venv" / "Scripts" / "python.exe",
            project / ".venv" / "bin" / "python",
        ]
    )


def _hunter_surface() -> str:
    """Return the Hunter MCP exposure mode.

    ``compact`` (default) keeps the full backend registry but only advertises a
    4-tool catalog gateway, staying under Claude/cc-switch's ~350 tool cap.
    ``full`` / ``raw`` / ``all`` expose every hunter_* and re_* tool directly.
    """
    value = os.environ.get("HUNTER_MCP_SURFACE", "compact").strip().lower()
    if value in {"full", "raw", "all"}:
        return "full"
    return "compact"


def _hunter_command() -> list[str]:
    hunter = _home() / ".agents" / "skills" / "hunter"
    entrypoint = hunter / "mcp_server.py"
    if not entrypoint.is_file():
        raise FileNotFoundError(f"Hunter MCP entrypoint not found: {entrypoint}")

    # Compact gateway lives in this workspace; it imports Hunter and re-exports
    # catalog/run tools so the model never sees 300+ schemas at once.
    if _hunter_surface() == "compact":
        gateway = _workspace_root() / "scripts" / "misc" / "hunter_mcp_compact_gateway.py"
        if not gateway.is_file():
            raise FileNotFoundError(f"Hunter compact gateway not found: {gateway}")
        target = gateway
    else:
        target = entrypoint

    # Avoid uv's cold-start project resolution when the managed environment is
    # already present.  uv remains a portable fallback for a fresh installation.
    python = _venv_python(hunter)
    if python:
        return [python, str(target)]

    uv = shutil.which("uv")
    if uv:
        return [uv, "run", "--project", str(hunter), "--with", "pyyaml", "python", str(target)]

    raise FileNotFoundError(
        "Hunter's managed Python environment and uv were not found"
    )


def _kali_command() -> list[str]:
    project = _workspace_root() / "tools" / "skills" / "mcp" / "KaliDockerMCP"
    entrypoint = project / "kali_docker_mcp.py"
    if not entrypoint.is_file():
        raise FileNotFoundError(f"Kali MCP entrypoint not found: {entrypoint}")

    python = _venv_python(project)
    if python:
        return [python, str(entrypoint)]

    uv = shutil.which("uv")
    if uv:
        return [uv, "run", "--project", str(project), "python", str(entrypoint)]

    raise FileNotFoundError(
        "Kali MCP's managed Python environment and uv were not found"
    )


def _node_executable() -> str:
    home = _home()
    node = _first_executable(
        [
            "node",
            home
            / ".codex"
            / "mcp"
            / "runtime"
            / "node-v22.23.2-win-x64"
            / "node.exe",
        ]
    )
    if not node:
        raise FileNotFoundError(
            "Node.js was not found on PATH or under ~/.codex/mcp/runtime"
        )
    return node


def _node_script(name: str) -> tuple[str, list[str]]:
    node = _node_executable()
    home = _home()
    if name == "chrome":
        script = (
            home
            / ".codex"
            / "mcp"
            / "chrome-mcp"
            / "bridge"
            / "node_modules"
            / "mcp-chrome-bridge"
            / "dist"
            / "mcp"
            / "mcp-server-stdio.js"
        )
        args: list[str] = [str(script)]
    elif name == "burp":
        script = (
            home
            / ".codex"
            / "mcp"
            / "burp-mcp"
            / "gateway"
            / "node_modules"
            / "supergateway"
            / "dist"
            / "index.js"
        )
        url = os.environ.get("BURP_MCP_SSE_URL", BURP_DEFAULT_URL).strip()
        args = [
            str(script),
            "--sse",
            url or BURP_DEFAULT_URL,
            "--outputTransport",
            "stdio",
            "--logLevel",
            "none",
        ]
    else:  # pragma: no cover - guarded by callers
        raise ValueError(f"unknown Node MCP server: {name}")

    if not script.is_file():
        raise FileNotFoundError(f"{name} MCP entrypoint not found: {script}")
    return node, args


def build_command(name: str) -> list[str]:
    """Build a direct argv list; never invoke a shell."""
    if name == "hunter":
        return _hunter_command()
    if name == "kali":
        return _kali_command()
    if name in {"chrome", "burp"}:
        command, args = _node_script(name)
        return [command, *args]
    raise ValueError(f"unknown MCP server: {name}")


def _burp_url() -> str:
    return os.environ.get("BURP_MCP_SSE_URL", BURP_DEFAULT_URL).strip() or BURP_DEFAULT_URL


def _probe_http(
    url: str,
    *,
    timeout: float,
    accept: str = "*/*",
) -> tuple[bool, str]:
    """Probe a local HTTP service without inheriting a system proxy."""
    request = urllib.request.Request(
        url,
        headers={
            "Accept": accept,
            "Cache-Control": "no-cache",
            "User-Agent": "open-tgtylab-mcp-launcher/1",
        },
        method="GET",
    )
    try:
        # A proxy can turn a local connection refusal into a long timeout.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=timeout) as response:
            status = getattr(response, "status", response.getcode())
            if 200 <= int(status) < 400:
                return True, f"HTTP {status}"
            return False, f"HTTP {status}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except (OSError, ValueError, socket.timeout) as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _probe_burp(url: str, timeout: float = BURP_PROBE_TIMEOUT) -> tuple[bool, str]:
    """Check the Burp SSE endpoint without hanging MCP startup."""
    return _probe_http(url, timeout=timeout, accept="text/event-stream")


def _chrome_stdio_config() -> Path:
    return (
        _home()
        / ".codex"
        / "mcp"
        / "chrome-mcp"
        / "bridge"
        / "node_modules"
        / "mcp-chrome-bridge"
        / "dist"
        / "mcp"
        / "stdio-config.json"
    )


def _chrome_mcp_url() -> str:
    """Resolve the URL used by the installed Chrome stdio bridge."""
    configured = os.environ.get("CHROME_MCP_URL", "").strip()
    if configured:
        return configured.rstrip("/")
    config = _chrome_stdio_config()
    try:
        data = json.loads(config.read_text(encoding="utf-8"))
        value = str(data.get("url") or "").strip()
        if value:
            return value.rstrip("/")
    except (OSError, ValueError, TypeError):
        pass
    return CHROME_DEFAULT_URL


def _chrome_ping_url(mcp_url: str) -> str:
    """Map a streamable-MCP URL to the standalone server's health endpoint."""
    parsed = urllib.parse.urlsplit(mcp_url)
    if not parsed.scheme or not parsed.netloc:
        return CHROME_DEFAULT_PING_URL
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, "/ping", "", "")
    )


def _chrome_start_server() -> Path:
    configured = os.environ.get("CHROME_MCP_START_SERVER", "").strip()
    if configured:
        return Path(configured).expanduser()
    return _home() / ".codex" / "mcp" / "chrome-mcp" / "start-server.js"


def _chrome_auto_start() -> bool:
    value = os.environ.get("CHROME_MCP_AUTO_START", "1").strip().lower()
    return value not in {"0", "false", "no", "off"}


def _start_chrome_backend(ping_url: str) -> tuple[bool, str]:
    """Start the standalone Chrome MCP HTTP backend once and wait for /ping."""
    script = _chrome_start_server()
    if not script.is_file():
        return False, f"Chrome MCP backend script not found: {script}"
    try:
        node = _node_executable()
    except FileNotFoundError as exc:
        return False, str(exc)

    log_dir = script.parent
    stdout_path = log_dir / "server-launch.log"
    stderr_path = log_dir / "server-launch.err"
    try:
        with stdout_path.open("a", encoding="utf-8") as stdout, stderr_path.open(
            "a", encoding="utf-8"
        ) as stderr:
            kwargs: dict[str, Any] = {
                "cwd": str(log_dir),
                "env": {
                    **os.environ,
                    "CHROME_MCP_URL": _chrome_mcp_url(),
                },
                "stdin": subprocess.DEVNULL,
                "stdout": stdout,
                "stderr": stderr,
            }
            if os.name == "nt":
                kwargs["creationflags"] = (
                    getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                    | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                    | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                )
            else:
                kwargs["start_new_session"] = True
            process = subprocess.Popen([node, str(script)], **kwargs)
    except OSError as exc:
        return False, f"Chrome MCP backend launch failed: {exc}"

    deadline = time.monotonic() + max(1.0, CHROME_START_TIMEOUT)
    last_reason = "not ready"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            try:
                tail = stderr_path.read_text(encoding="utf-8", errors="replace")[-500:]
            except OSError:
                tail = ""
            detail = f"; stderr tail: {tail.strip()}" if tail.strip() else ""
            return False, f"Chrome MCP backend exited with code {process.returncode}{detail}"
        available, reason = _probe_http(
            ping_url, timeout=CHROME_PROBE_TIMEOUT, accept="application/json"
        )
        if available:
            return True, f"started (pid {process.pid}; {reason})"
        last_reason = reason
        time.sleep(0.25)
    return False, f"Chrome MCP backend did not become ready: {last_reason}"


def _ensure_chrome_backend() -> tuple[bool, str]:
    """Ensure the HTTP backend required by mcp-server-stdio.js is reachable."""
    mcp_url = _chrome_mcp_url()
    ping_url = _chrome_ping_url(mcp_url)
    available, reason = _probe_http(
        ping_url, timeout=CHROME_PROBE_TIMEOUT, accept="application/json"
    )
    if available:
        return True, f"already running ({reason})"
    if not _chrome_auto_start():
        return False, f"{reason}; auto-start disabled"
    return _start_chrome_backend(ping_url)


def _json_bytes(message: dict[str, Any]) -> bytes:
    return json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _write_json(stream: BinaryIO, message: dict[str, Any], framed: bool) -> None:
    payload = _json_bytes(message)
    if framed:
        stream.write(f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii"))
        stream.write(payload)
    else:
        stream.write(payload + b"\n")
    stream.flush()


def _iter_messages(stream: BinaryIO) -> Iterator[tuple[dict[str, Any], bool]]:
    """Read both newline JSON-RPC and Content-Length MCP framing."""
    while True:
        first = stream.readline()
        if not first:
            return
        if not first.strip():
            continue
        if first.lower().startswith(b"content-length:"):
            headers = first
            while True:
                line = stream.readline()
                if not line:
                    return
                if not line.strip():
                    break
                headers += line
            try:
                length = int(first.split(b":", 1)[1].strip())
            except (ValueError, IndexError):
                continue
            body = stream.read(length)
            if len(body) != length:
                return
            try:
                value = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if isinstance(value, dict):
                yield value, True
            continue
        try:
            value = json.loads(first.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if isinstance(value, dict):
            yield value, False


def _rpc_error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _degraded_tool(url: str, reason: str) -> dict[str, Any]:
    return {
        "name": "burp_status",
        "description": (
            "Report whether the optional Burp Suite SSE bridge is reachable. "
            "The degraded bridge never fabricates Burp findings."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    }


def _degraded_burp_server(url: str, reason: str) -> int:
    """Serve a tiny honest MCP endpoint when Burp is not running.

    This keeps Codex initialization deterministic.  It exposes only a status
    tool and explicitly reports that Burp operations are unavailable.
    """
    print(f"mcp_stdio_launcher: Burp unavailable ({reason}); using degraded MCP mode", file=sys.stderr, flush=True)
    state = {
        "url": url,
        "available_at_start": False,
        "probe": reason,
        "mode": "degraded",
        "message": "Start Burp Suite's MCP SSE service and restart this MCP server to enable Burp tools.",
    }
    for request, framed in _iter_messages(sys.stdin.buffer):
        method = request.get("method")
        request_id = request.get("id")
        if method == "initialize":
            params = request.get("params") or {}
            protocol = params.get("protocolVersion", MCP_FALLBACK_PROTOCOL)
            result = {
                "protocolVersion": protocol,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "burp_mcp_degraded", "version": "1.0.0"},
                "instructions": state["message"],
            }
            _write_json(sys.stdout.buffer, {"jsonrpc": "2.0", "id": request_id, "result": result}, framed)
        elif method in {"notifications/initialized", "notifications/cancelled", "notifications/progress"}:
            continue
        elif method == "ping":
            _write_json(sys.stdout.buffer, {"jsonrpc": "2.0", "id": request_id, "result": {}}, framed)
        elif method == "tools/list":
            _write_json(
                sys.stdout.buffer,
                {"jsonrpc": "2.0", "id": request_id, "result": {"tools": [_degraded_tool(url, reason)]}},
                framed,
            )
        elif method == "tools/call":
            params = request.get("params") or {}
            if params.get("name") != "burp_status":
                _write_json(sys.stdout.buffer, _rpc_error(request_id, -32602, "Only burp_status is available while Burp is offline"), framed)
                continue
            # Re-probe on every call so the operator gets useful diagnostics;
            # changing modes mid-session is intentionally avoided because MCP
            # clients cache the tool list during initialization.
            available, probe_reason = _probe_burp(url)
            result = {
                "content": [{"type": "text", "text": json.dumps({**state, "available_now": available, "probe_now": probe_reason}, ensure_ascii=False)}],
                "isError": False,
            }
            _write_json(sys.stdout.buffer, {"jsonrpc": "2.0", "id": request_id, "result": result}, framed)
        elif method in {"resources/list", "prompts/list"}:
            key = "resources" if method == "resources/list" else "prompts"
            _write_json(sys.stdout.buffer, {"jsonrpc": "2.0", "id": request_id, "result": {key: []}}, framed)
        elif request_id is not None:
            _write_json(sys.stdout.buffer, _rpc_error(request_id, -32601, f"Method not found: {method}"), framed)
    return 0


def _run_child(command: list[str], workspace: Path, environment: dict[str, str], server: str) -> int:
    try:
        return subprocess.call(command, cwd=str(workspace), env=environment)
    except OSError as exc:
        print(f"mcp_stdio_launcher: failed to launch {server}: {exc}", file=sys.stderr)
        return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("server", choices=("hunter", "kali", "chrome", "burp"))
    args = parser.parse_args(argv)

    workspace = _workspace_root()
    environment = os.environ.copy()
    environment["OPEN_TGTYLAB_ROOT"] = str(workspace)
    # Default Hunter to the compact catalog surface unless the operator opts into
    # the raw 300+ tool server (which exceeds common model tool caps).
    environment.setdefault("HUNTER_MCP_SURFACE", "compact")
    if args.server == "hunter":
        environment.setdefault("HUNTER_ROOT", str(_home() / ".agents" / "skills" / "hunter"))

    if args.server == "burp":
        url = _burp_url()
        try:
            command = build_command(args.server)
        except (FileNotFoundError, ValueError) as exc:
            return _degraded_burp_server(url, str(exc))
        available, reason = _probe_burp(url)
        if not available:
            return _degraded_burp_server(url, reason)
        return _run_child(command, workspace, environment, args.server)

    if args.server == "chrome":
        available, reason = _ensure_chrome_backend()
        if not available:
            print(
                f"mcp_stdio_launcher: Chrome MCP backend unavailable ({reason})",
                file=sys.stderr,
                flush=True,
            )
            return 2
        # Keep the bridge's diagnostics in stderr while making the resolved
        # backend URL visible to custom launchers/tests.  The installed bridge
        # reads stdio-config.json, so the default URL remains authoritative.
        environment.setdefault("CHROME_MCP_URL", _chrome_mcp_url())

    try:
        command = build_command(args.server)
    except (FileNotFoundError, ValueError) as exc:
        print(f"mcp_stdio_launcher: {exc}", file=sys.stderr)
        return 2

    return _run_child(command, workspace, environment, args.server)


if __name__ == "__main__":
    raise SystemExit(main())
