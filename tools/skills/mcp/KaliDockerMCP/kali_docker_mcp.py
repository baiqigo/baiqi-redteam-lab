"""MCP bridge for an already-running Dockerized Kali tool container.

The bridge deliberately executes argv lists (never a user-built shell string) for
catalogued tools. High-risk entries and the shell escape hatch are opt-in through
KALI_DOCKER_ALLOW_HIGH_RISK=1. File transfer is constrained to explicit workspace
and container roots so analysis artifacts remain reviewable.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import time
from pathlib import Path, PurePosixPath
from typing import Any

from mcp.server.fastmcp import FastMCP

from asset_decision import decide_text


PACKAGE_ROOT = Path(__file__).resolve().parent
WORKSPACE_ROOT = Path(os.environ.get("OPEN_TGTYLAB_ROOT", "")).expanduser().resolve() if os.environ.get("OPEN_TGTYLAB_ROOT") else next(
    (p for p in [PACKAGE_ROOT, *PACKAGE_ROOT.parents] if (p / "AGENTS.md").exists()),
    PACKAGE_ROOT.parents[3],
)
CONFIG_PATH = PACKAGE_ROOT / "kali_tools.json"
SERVER_NAME = "kali_docker_tools"
DEFAULT_CONTAINER = os.environ.get("KALI_DOCKER_CONTAINER", "kali-tools")
CONTAINER = DEFAULT_CONTAINER
DOCKER_BIN = os.environ.get("DOCKER_BIN") or shutil.which("docker") or "docker"
MAX_OUTPUT = int(os.environ.get("KALI_DOCKER_MAX_OUTPUT", "120000"))
MAX_TIMEOUT = int(os.environ.get("KALI_DOCKER_MAX_TIMEOUT", "1800"))
ALLOW_HIGH_RISK = os.environ.get("KALI_DOCKER_ALLOW_HIGH_RISK", "0").lower() in {"1", "true", "yes", "on"}
# Default outbound HTTP(S) proxy for Kali tools. Overrides stale container Config.Env
# (e.g. dead WSL gateway IPs) on every docker exec without rebuilding the container.
# Set KALI_DOCKER_HTTP_PROXY= to disable; or point at another host proxy.
DEFAULT_HTTP_PROXY = "http://host.docker.internal:17890"
DEFAULT_NO_PROXY = "localhost,127.0.0.1,::1,host.docker.internal"

mcp = FastMCP(SERVER_NAME)


def _resolve_http_proxy() -> str | None:
    """Return the active HTTP proxy URL, or None to leave container env alone / clear it.

    Priority:
    1. KALI_DOCKER_HTTP_PROXY (explicit, including empty string to disable)
    2. HTTPS_PROXY / https_proxy / HTTP_PROXY / http_proxy from the MCP host process
    3. DEFAULT_HTTP_PROXY
    """
    if "KALI_DOCKER_HTTP_PROXY" in os.environ:
        value = os.environ.get("KALI_DOCKER_HTTP_PROXY", "").strip()
        return value or None
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        value = (os.environ.get(key) or "").strip()
        if value:
            return value
    return DEFAULT_HTTP_PROXY


def _resolve_no_proxy() -> str:
    if "KALI_DOCKER_NO_PROXY" in os.environ:
        return os.environ.get("KALI_DOCKER_NO_PROXY", "").strip() or DEFAULT_NO_PROXY
    for key in ("NO_PROXY", "no_proxy"):
        value = (os.environ.get(key) or "").strip()
        if value:
            return value
    return DEFAULT_NO_PROXY


def _exec_env_args() -> list[str]:
    """Build docker exec -e flags so tool runs always get a working proxy."""
    proxy = _resolve_http_proxy()
    no_proxy = _resolve_no_proxy()
    if not proxy:
        # Explicitly clear so a broken container Config.Env cannot poison the run.
        pairs = [
            ("http_proxy", ""),
            ("https_proxy", ""),
            ("HTTP_PROXY", ""),
            ("HTTPS_PROXY", ""),
            ("ALL_PROXY", ""),
            ("all_proxy", ""),
            ("NO_PROXY", no_proxy),
            ("no_proxy", no_proxy),
        ]
    else:
        pairs = [
            ("http_proxy", proxy),
            ("https_proxy", proxy),
            ("HTTP_PROXY", proxy),
            ("HTTPS_PROXY", proxy),
            ("ALL_PROXY", proxy),
            ("all_proxy", proxy),
            ("NO_PROXY", no_proxy),
            ("no_proxy", no_proxy),
        ]
    args: list[str] = []
    for key, value in pairs:
        args.extend(["-e", f"{key}={value}"])
    return args


def _load_catalog() -> dict[str, Any]:
    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    entries = data.get("tools", [])
    if not isinstance(entries, list):
        raise ValueError("kali_tools.json: tools must be a list")
    return {str(entry["name"]): entry for entry in entries}


CATALOG = _load_catalog()


def _truncate(value: str) -> str:
    if len(value) <= MAX_OUTPUT:
        return value
    return value[:MAX_OUTPUT] + f"\n...[truncated at {MAX_OUTPUT} characters]"


def _process(argv: list[str], timeout: int = 60, input_text: str | None = None) -> dict[str, Any]:
    started = time.monotonic()
    try:
        startupinfo = None
        creationflags = 0
        if os.name == "nt":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            creationflags = subprocess.CREATE_NO_WINDOW
        completed = subprocess.run(
            argv,
            cwd=str(WORKSPACE_ROOT),
            input=input_text,
            stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            startupinfo=startupinfo,
            creationflags=creationflags,
        )
        return {
            "ok": completed.returncode == 0,
            "argv": argv,
            "returncode": completed.returncode,
            "stdout": _truncate(completed.stdout),
            "stderr": _truncate(completed.stderr),
            "duration_ms": round((time.monotonic() - started) * 1000),
        }
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode("utf-8", "replace")
        stderr = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr or b"").decode("utf-8", "replace")
        return {
            "ok": False,
            "argv": argv,
            "returncode": None,
            "timed_out": True,
            "stdout": _truncate(stdout),
            "stderr": _truncate(stderr),
            "error": f"timeout after {timeout}s",
            "duration_ms": round((time.monotonic() - started) * 1000),
        }
    except OSError as exc:
        return {
            "ok": False,
            "argv": argv,
            "returncode": None,
            "stdout": "",
            "stderr": "",
            "error": f"failed to start process: {exc}",
            "duration_ms": round((time.monotonic() - started) * 1000),
        }


def _docker(args: list[str], timeout: int = 60, input_text: str | None = None) -> dict[str, Any]:
    result = _process([DOCKER_BIN, *args], timeout=timeout, input_text=input_text)
    result["backend"] = "docker"
    result["container"] = CONTAINER
    return result


def _container_exec(argv: list[str], timeout: int = 60, input_text: str | None = None) -> dict[str, Any]:
    if not argv or any(not isinstance(item, str) for item in argv):
        return {"ok": False, "error": "container command must be a non-empty string argv list"}
    # -e flags override container Config.Env (including the dead 172.26.208.1 proxy).
    return _docker(["exec", *_exec_env_args(), CONTAINER, *argv], timeout=timeout, input_text=input_text)


def _value(parameters: dict[str, Any], name: str) -> Any:
    value = parameters.get(name, "")
    if value is None:
        return ""
    return value


def _split_arg_value(value: Any) -> list[str]:
    if value in (None, ""):
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    if not isinstance(value, str):
        return [str(value)]
    return shlex.split(value, posix=True)


def _render_tool(entry: dict[str, Any], parameters: dict[str, Any]) -> list[str]:
    specs = entry.get("params", {})
    unknown = sorted(set(parameters) - set(specs))
    if unknown:
        raise ValueError(f"unknown parameters: {', '.join(unknown)}")
    for name, spec in specs.items():
        if spec.get("required") and _value(parameters, name) in (None, "", []):
            raise ValueError(f"missing required parameter: {name}")

    rendered: list[str] = [str(entry["binary"])]
    for group in entry.get("argv_groups", []):
        placeholders: list[str] = []
        for token in group:
            placeholders.extend(part[1] for part in __import__("re").finditer(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", str(token)))
        if any(_value(parameters, name) in (None, "", []) for name in placeholders):
            continue
        for raw_token in group:
            token = str(raw_token)
            if token.startswith("{") and token.endswith("}") and token.count("{") == 1:
                name = token[1:-1]
                if specs.get(name, {}).get("type") == "args":
                    rendered.extend(_split_arg_value(_value(parameters, name)))
                    continue
            for name in specs:
                marker = "{" + name + "}"
                if marker in token:
                    value = _value(parameters, name)
                    if specs.get(name, {}).get("type") == "args":
                        raise ValueError(f"args parameter {name} must occupy a complete argv token")
                    token = token.replace(marker, str(value))
            if token:
                rendered.append(token)
    return rendered


def _high_risk_blocked(entry: dict[str, Any]) -> dict[str, Any] | None:
    if entry.get("risk") == "high" and not ALLOW_HIGH_RISK:
        return {
            "ok": False,
            "blocked": True,
            "reason": "high-risk Kali tool is disabled by default",
            "enable_with": "KALI_DOCKER_ALLOW_HIGH_RISK=1",
            "tool": entry.get("name"),
        }
    return None


def _resolve_inside(path_value: str | Path) -> Path:
    path = Path(path_value).expanduser()
    if not path.is_absolute():
        path = WORKSPACE_ROOT / path
    return path.resolve()


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _remote_path(value: str) -> str:
    path = PurePosixPath(value)
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("remote path must be absolute and cannot contain '..'")
    roots = [PurePosixPath(item) for item in ["/tmp", "/workspace", "/data", "/root", "/opt"]]
    if not any(path == root or root in path.parents for root in roots):
        raise ValueError("remote path must be under /tmp, /workspace, /data, /root, or /opt")
    return str(path)


def _allowed_local_output(path: Path) -> bool:
    roots = [WORKSPACE_ROOT / name for name in ("exports", "cases", "notes", "reports", "patches", "tmp")]
    return any(_is_relative_to(path, root.resolve()) for root in roots if root.exists()) or any(
        _is_relative_to(path, root) for root in roots
    )


@mcp.tool()
def kali_healthcheck() -> dict[str, Any]:
    """检查 Docker、Kali 容器运行状态以及容器内基础身份。"""
    inspect = _process([DOCKER_BIN, "inspect", "--format={{.State.Running}}", CONTAINER], timeout=20)
    if not inspect["ok"]:
        return {"ok": False, "container": CONTAINER, "docker": inspect}
    identity = _container_exec(["sh", "-lc", "id; printf '\\n'; cat /etc/os-release | sed -n '1,5p'"], timeout=20)
    proxy = _resolve_http_proxy()
    return {
        "ok": identity["ok"],
        "container": CONTAINER,
        "docker": inspect,
        "identity": identity,
        "proxy": {
            "http_proxy": proxy,
            "no_proxy": _resolve_no_proxy(),
            "source": (
                "KALI_DOCKER_HTTP_PROXY"
                if "KALI_DOCKER_HTTP_PROXY" in os.environ
                else "host_process"
                if any((os.environ.get(k) or "").strip() for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"))
                else "default"
            ),
            "note": "Injected on every docker exec via -e; overrides stale container Config.Env",
        },
    }


@mcp.tool()
def kali_tool_catalog(category: str = "") -> dict[str, Any]:
    """列出可用 Kali 工具、类别、参数和风险策略。"""
    entries = list(CATALOG.values())
    if category:
        entries = [entry for entry in entries if entry.get("category") == category]
    return {
        "ok": True,
        "container": CONTAINER,
        "count": len(entries),
        "high_risk_enabled": ALLOW_HIGH_RISK,
        "tools": [
            {
                "name": entry["name"],
                "description": entry["description"],
                "category": entry.get("category", ""),
                "binary": entry["binary"],
                "risk": entry.get("risk", "low"),
                "params": entry.get("params", {}),
            }
            for entry in entries
        ],
    }


@mcp.tool()
def kali_asset_decide(assets_json: str, owned_domains: list[str] | None = None, mode: str = "balanced") -> dict[str, Any]:
    """对 JSON/JSONL 资产结果做离线归属分层、排序和下一步行动规划。

    该工具不访问网络、不启动扫描；主动动作仍需经过 Hunter scope/授权门。
    """
    try:
        result = decide_text(assets_json, owned_domains=owned_domains or [], mode=mode)
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}
    result["ok"] = True
    return result


@mcp.tool()
def kali_installed_tools(names: list[str] | None = None) -> dict[str, Any]:
    """探测 Kali 容器中目录收录的工具是否已安装。"""
    selected = names or list(CATALOG)
    unknown = sorted(set(selected) - set(CATALOG))
    if unknown:
        return {"ok": False, "error": f"unknown catalog tools: {', '.join(unknown)}"}
    results: list[dict[str, Any]] = []
    for name in selected:
        entry = CATALOG[name]
        binary = str(entry["binary"])
        probe = _container_exec(["sh", "-lc", f"command -v -- {shlex.quote(binary)}"], timeout=15)
        results.append({"name": name, "binary": binary, "installed": probe["ok"], "path": probe.get("stdout", "").strip(), "stderr": probe.get("stderr", "").strip()})
    return {"ok": True, "container": CONTAINER, "tools": results}


@mcp.tool()
def kali_run(tool: str, parameters: dict[str, Any] | None = None, timeout_seconds: int = 120, input_text: str | None = None) -> dict[str, Any]:
    """按目录安全渲染并执行一个 Kali 工具；参数使用字典，flags 可传 shell-like 字符串或字符串数组。"""
    if tool not in CATALOG:
        return {"ok": False, "error": f"unknown catalog tool: {tool}", "available_hint": "call kali_tool_catalog()"}
    entry = CATALOG[tool]
    blocked = _high_risk_blocked(entry)
    if blocked:
        return blocked
    try:
        argv = _render_tool(entry, parameters or {})
    except (ValueError, TypeError) as exc:
        return {"ok": False, "tool": tool, "error": str(exc)}
    timeout = max(1, min(int(timeout_seconds), MAX_TIMEOUT))
    result = _container_exec(argv, timeout=timeout, input_text=input_text)
    result.update({"tool": tool, "risk": entry.get("risk", "low"), "command": argv[0]})
    return result


@mcp.tool()
def kali_upload(local_path: str, remote_path: str) -> dict[str, Any]:
    """把工作区文件上传到 Kali 的受限目录（/tmp、/workspace、/data、/root、/opt）。"""
    local = _resolve_inside(local_path)
    if not local.exists() or not local.is_file():
        return {"ok": False, "error": f"local file does not exist: {local}"}
    if not _is_relative_to(local, WORKSPACE_ROOT) or _is_relative_to(local, WORKSPACE_ROOT / ".git"):
        return {"ok": False, "error": "local_path must stay inside the workspace and outside .git"}
    try:
        remote = _remote_path(remote_path)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    result = _docker(["cp", str(local), f"{CONTAINER}:{remote}"], timeout=120)
    result.update({"local_path": str(local), "remote_path": remote, "operation": "upload"})
    return result


@mcp.tool()
def kali_download(remote_path: str, local_path: str) -> dict[str, Any]:
    """从 Kali 的受限目录下载分析产物到 exports/cases/notes/reports/patches/tmp。"""
    try:
        remote = _remote_path(remote_path)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    local = _resolve_inside(local_path)
    if not _is_relative_to(local, WORKSPACE_ROOT) or not _allowed_local_output(local):
        return {"ok": False, "error": "local_path must be under exports, cases, notes, reports, patches, or tmp"}
    local.parent.mkdir(parents=True, exist_ok=True)
    result = _docker(["cp", f"{CONTAINER}:{remote}", str(local)], timeout=120)
    result.update({"local_path": str(local), "remote_path": remote, "operation": "download"})
    return result


def main() -> None:
    global CONTAINER, ALLOW_HIGH_RISK, DOCKER_BIN
    parser = argparse.ArgumentParser(description="MCP bridge for Dockerized Kali tools")
    parser.add_argument("--container", default=CONTAINER)
    parser.add_argument("--docker-bin", default=DOCKER_BIN)
    parser.add_argument("--allow-high-risk", action="store_true")
    args = parser.parse_args()
    CONTAINER = args.container
    DOCKER_BIN = args.docker_bin
    ALLOW_HIGH_RISK = ALLOW_HIGH_RISK or args.allow_high_risk
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
