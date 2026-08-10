#!/usr/bin/env python3
"""Compact MCP surface for Hunter without deleting backend tools.

Claude Code / cc-switch style gateways reject prompts once the model-facing
tool list exceeds ~350 entries. Hunter alone registers ~303 tools (core +
merged reverse_lab). Exposing them all alongside Burp/Chrome/Kali and the
built-in Claude tools trips:

  Maximum tools limit reached. N tools have been provided but the maximum is 350.

This gateway keeps the full Hunter registry in-process and only advertises a
Kali-style catalog surface:

  hunter_healthcheck   backend inventory + mode
  hunter_tool_catalog  search/filter the full tool list
  hunter_tool_schema   full input schema for one tool
  hunter_run           call any backend tool by name

Set HUNTER_MCP_SURFACE=full on the launcher to bypass this wrapper and expose
the raw Hunter FastMCP server (debugging / hosts without the 350 cap).
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any


def _hunter_root() -> Path:
    configured = os.environ.get("HUNTER_ROOT", "").strip()
    if configured:
        path = Path(configured).expanduser()
        if path.is_dir():
            return path.resolve()
    default = Path.home() / ".agents" / "skills" / "hunter"
    if default.is_dir():
        return default.resolve()
    raise FileNotFoundError(
        "Hunter not found. Install to ~/.agents/skills/hunter or set HUNTER_ROOT."
    )


def _load_hunter_module(hunter_root: Path):
    entrypoint = hunter_root / "mcp_server.py"
    if not entrypoint.is_file():
        raise FileNotFoundError(f"Hunter entrypoint missing: {entrypoint}")

    # Ensure Hunter imports resolve (core.*, payloads.*, ...).
    root_str = str(hunter_root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)

    # OPEN_TGTYLAB_ROOT is required for reverse_lab merge.
    if not os.environ.get("OPEN_TGTYLAB_ROOT"):
        # Best-effort: gateway lives at <workspace>/scripts/misc/...
        workspace = Path(__file__).resolve().parents[2]
        os.environ["OPEN_TGTYLAB_ROOT"] = str(workspace)

    module_name = "_opentgtylab_hunter_backend"
    spec = importlib.util.spec_from_file_location(module_name, entrypoint)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load Hunter entrypoint: {entrypoint}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def _tool_manager(module: Any):
    mcp = getattr(module, "mcp", None)
    manager = getattr(mcp, "_tool_manager", None)
    tools = getattr(manager, "_tools", None)
    if not isinstance(tools, dict):
        raise RuntimeError("Hunter FastMCP tool registry is unavailable")
    return manager, tools


def _tool_brief(name: str, tool: Any) -> dict[str, Any]:
    description = (getattr(tool, "description", None) or "").strip()
    if len(description) > 180:
        description = description[:177] + "..."
    prefix = "re" if name.startswith("re_") else "hunter"
    category = name.split("_", 2)[1] if name.startswith(("hunter_", "re_")) else "other"
    return {
        "name": name,
        "prefix": prefix,
        "category": category,
        "description": description,
    }


def _parse_args(arguments: Any) -> dict[str, Any]:
    if arguments is None or arguments == "":
        return {}
    if isinstance(arguments, dict):
        return arguments
    if isinstance(arguments, str):
        text = arguments.strip()
        if not text:
            return {}
        try:
            value = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"arguments must be a JSON object string: {exc}") from exc
        if not isinstance(value, dict):
            raise ValueError("arguments JSON must decode to an object")
        return value
    raise ValueError("arguments must be a dict or JSON object string")


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def build_gateway(module: Any | None = None):
    """Build the compact FastMCP server around a loaded Hunter backend."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:  # pragma: no cover
        raise SystemExit(
            "mcp package missing in the Hunter Python environment "
            '(install "mcp>=1.20,<1.29")'
        ) from exc

    if module is None:
        module = _load_hunter_module(_hunter_root())
    manager, tools = _tool_manager(module)

    gateway = FastMCP(
        name="hunter_tools",
        instructions=(
            "Compact Hunter gateway. Backend keeps the full tool registry; "
            "discover tools with hunter_tool_catalog, inspect schemas with "
            "hunter_tool_schema, and execute with hunter_run(tool_name, arguments). "
            "Do not assume the raw hunter_* / re_* tools are listed in this session."
        ),
    )

    @gateway.tool()
    def hunter_healthcheck() -> str:
        """Report compact-gateway status and backend tool inventory counts."""
        hunter_n = sum(1 for name in tools if name.startswith("hunter_"))
        reverse_n = sum(1 for name in tools if name.startswith("re_"))
        other_n = len(tools) - hunter_n - reverse_n
        contract = {}
        contract_path = _hunter_root() / "integration-contract.json"
        if contract_path.is_file():
            try:
                contract = json.loads(contract_path.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                contract = {}
        return _json(
            {
                "status": "ok",
                "mode": "compact",
                "gateway_tools": [
                    "hunter_healthcheck",
                    "hunter_tool_catalog",
                    "hunter_tool_schema",
                    "hunter_run",
                ],
                "backend_tool_count": len(tools),
                "backend_hunter_tools": hunter_n,
                "backend_reverse_tools": reverse_n,
                "backend_other_tools": other_n,
                "hunter_root": str(_hunter_root()),
                "open_tgtylab_root": os.environ.get("OPEN_TGTYLAB_ROOT"),
                "contract_version": contract.get("contract_version"),
                "minimum_tool_count": contract.get("minimum_tool_count"),
                "hint": (
                    "All backend tools remain callable via hunter_run. "
                    "Use hunter_tool_catalog to discover names."
                ),
            }
        )

    @gateway.tool()
    def hunter_tool_catalog(
        query: str = "",
        prefix: str = "",
        category: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> str:
        """Search the full Hunter backend tool list without loading every schema.

        Args:
            query: Case-insensitive substring match on name or description.
            prefix: ``hunter`` or ``re`` (also accepts ``hunter_`` / ``re_``).
            category: Second underscore segment, e.g. ``scope``, ``browser``, ``burp``.
            limit: Max rows to return (1-200, default 50).
            offset: Pagination offset.
        """
        q = (query or "").strip().lower()
        p = (prefix or "").strip().lower().rstrip("_")
        cat = (category or "").strip().lower()
        try:
            lim = max(1, min(int(limit), 200))
        except (TypeError, ValueError):
            lim = 50
        try:
            off = max(0, int(offset))
        except (TypeError, ValueError):
            off = 0

        matched: list[dict[str, Any]] = []
        for name in sorted(tools):
            tool = tools[name]
            brief = _tool_brief(name, tool)
            if p and brief["prefix"] != p and not name.startswith(f"{p}_"):
                continue
            if cat and brief["category"] != cat:
                continue
            if q:
                hay = f"{name} {brief['description']}".lower()
                if q not in hay:
                    continue
            matched.append(brief)

        page = matched[off : off + lim]
        return _json(
            {
                "status": "ok",
                "total_backend": len(tools),
                "matched": len(matched),
                "offset": off,
                "limit": lim,
                "tools": page,
                "next_offset": off + lim if off + lim < len(matched) else None,
            }
        )

    @gateway.tool()
    def hunter_tool_schema(tool_name: str) -> str:
        """Return the full input schema and description for one backend tool."""
        name = (tool_name or "").strip()
        if not name:
            return _json({"status": "error", "error": "tool_name is required"})
        tool = tools.get(name)
        if tool is None:
            # Soft suggestions
            lowered = name.lower()
            suggestions = [n for n in sorted(tools) if lowered in n.lower()][:10]
            return _json(
                {
                    "status": "error",
                    "error": f"unknown backend tool: {name}",
                    "suggestions": suggestions,
                }
            )
        parameters = getattr(tool, "parameters", None) or {}
        description = getattr(tool, "description", None) or ""
        return _json(
            {
                "status": "ok",
                "name": name,
                "description": description,
                "parameters": parameters,
                "is_async": bool(getattr(tool, "is_async", False)),
            }
        )

    @gateway.tool()
    async def hunter_run(tool_name: str, arguments: Any = None) -> str:
        """Execute any Hunter backend tool by name.

        Args:
            tool_name: Exact backend tool name from hunter_tool_catalog
                (e.g. ``hunter_scope_set``, ``re_triage_pe``).
            arguments: Dict or JSON-object string of tool arguments.
        """
        name = (tool_name or "").strip()
        if not name:
            return _json({"status": "error", "error": "tool_name is required"})
        if name in {
            "hunter_healthcheck",
            "hunter_tool_catalog",
            "hunter_tool_schema",
            "hunter_run",
        }:
            return _json(
                {
                    "status": "error",
                    "error": f"{name} is a gateway tool; call it directly, not via hunter_run",
                }
            )
        if name not in tools:
            lowered = name.lower()
            suggestions = [n for n in sorted(tools) if lowered in n.lower()][:10]
            return _json(
                {
                    "status": "error",
                    "error": f"unknown backend tool: {name}",
                    "suggestions": suggestions,
                }
            )
        try:
            args = _parse_args(arguments)
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc), "tool": name})

        try:
            result = await manager.call_tool(name, args)
        except Exception as exc:  # noqa: BLE001 - surface backend errors to the model
            return _json(
                {
                    "status": "error",
                    "tool": name,
                    "error": str(exc),
                    "error_type": type(exc).__name__,
                    "traceback": traceback.format_exc()[-2000:],
                }
            )

        if isinstance(result, str):
            return result
        if isinstance(result, (dict, list, int, float, bool)) or result is None:
            return _json(result)
        # FastMCP may return content blocks / models
        if hasattr(result, "model_dump"):
            try:
                return _json(result.model_dump())
            except Exception:  # noqa: BLE001
                pass
        return _json({"status": "ok", "tool": name, "result": str(result)})

    return gateway, module, tools


def main() -> None:
    surface = os.environ.get("HUNTER_MCP_SURFACE", "compact").strip().lower()
    if surface in {"full", "raw", "all"}:
        # Escape hatch: run the real Hunter server unchanged.
        hunter_root = _hunter_root()
        entrypoint = hunter_root / "mcp_server.py"
        root_str = str(hunter_root)
        if root_str not in sys.path:
            sys.path.insert(0, root_str)
        spec = importlib.util.spec_from_file_location("__main_hunter__", entrypoint)
        if spec is None or spec.loader is None:
            raise SystemExit(f"Unable to load {entrypoint}")
        module = importlib.util.module_from_spec(spec)
        sys.modules["__main_hunter__"] = module
        spec.loader.exec_module(module)
        if hasattr(module, "main"):
            module.main()
        else:
            module.mcp.run(transport="stdio")
        return

    gateway, _module, tools = build_gateway()
    print(
        f"[hunter_compact] backend_tools={len(tools)} surface=4 "
        f"(set HUNTER_MCP_SURFACE=full for raw server)",
        file=sys.stderr,
        flush=True,
    )
    gateway.run(transport="stdio")


if __name__ == "__main__":
    # Avoid Windows Proactor noise when clients disconnect mid-call.
    if sys.platform == "win32":
        try:
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass
    main()
