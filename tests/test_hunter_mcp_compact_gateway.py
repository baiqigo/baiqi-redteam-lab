"""Unit tests for the Hunter compact MCP gateway."""
from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts" / "misc"
sys.path.insert(0, str(SCRIPTS))

import hunter_mcp_compact_gateway as gateway  # noqa: E402


class _FakeTool:
    def __init__(self, name: str, description: str = "", parameters: dict | None = None):
        self.name = name
        self.description = description
        self.parameters = parameters or {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        }
        self.is_async = False


class _FakeManager:
    def __init__(self, tools: dict[str, _FakeTool]):
        self._tools = tools

    async def call_tool(self, name: str, arguments: dict[str, Any], **_: Any) -> Any:
        if name not in self._tools:
            raise KeyError(name)
        return {"tool": name, "arguments": arguments, "status": "ok"}


class HunterCompactGatewayTests(unittest.TestCase):
    def _module(self) -> SimpleNamespace:
        tools = {
            "hunter_scope_set": _FakeTool(
                "hunter_scope_set",
                "Set engagement scope",
                {"type": "object", "properties": {"target": {"type": "string"}}},
            ),
            "hunter_surface_discover": _FakeTool(
                "hunter_surface_discover",
                "Discover attack surface",
            ),
            "re_triage_pe": _FakeTool("re_triage_pe", "PE triage helper"),
        }
        manager = _FakeManager(tools)
        mcp = SimpleNamespace(_tool_manager=manager)
        return SimpleNamespace(mcp=mcp)

    def test_build_gateway_exposes_only_four_tools(self) -> None:
        gw, _module, backend = gateway.build_gateway(self._module())
        names = sorted(gw._tool_manager._tools)
        self.assertEqual(
            names,
            [
                "hunter_healthcheck",
                "hunter_run",
                "hunter_tool_catalog",
                "hunter_tool_schema",
            ],
        )
        self.assertEqual(len(backend), 3)

    def test_catalog_filters_and_run_forwards(self) -> None:
        gw, _module, _backend = gateway.build_gateway(self._module())
        catalog_tool = gw._tool_manager._tools["hunter_tool_catalog"]
        raw = asyncio.run(catalog_tool.run({"query": "scope", "limit": 10}))
        # FastMCP may wrap results; accept str or content blocks.
        text = raw if isinstance(raw, str) else str(raw)
        if not isinstance(raw, str):
            # tool.run with convert may return list of content; call fn directly
            text = catalog_tool.fn(query="scope", limit=10)
        data = json.loads(text)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["matched"], 1)
        self.assertEqual(data["tools"][0]["name"], "hunter_scope_set")

        run_tool = gw._tool_manager._tools["hunter_run"]
        result_text = asyncio.run(
            run_tool.fn(tool_name="hunter_scope_set", arguments={"target": "https://example.test"})
        )
        result = json.loads(result_text)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["tool"], "hunter_scope_set")
        self.assertEqual(result["arguments"]["target"], "https://example.test")

    def test_schema_unknown_tool_suggests(self) -> None:
        gw, _module, _backend = gateway.build_gateway(self._module())
        schema_tool = gw._tool_manager._tools["hunter_tool_schema"]
        text = schema_tool.fn(tool_name="scope")
        data = json.loads(text)
        self.assertEqual(data["status"], "error")
        self.assertIn("hunter_scope_set", data["suggestions"])

    def test_parse_args_accepts_json_string(self) -> None:
        self.assertEqual(gateway._parse_args('{"a": 1}'), {"a": 1})
        self.assertEqual(gateway._parse_args({}), {})
        with self.assertRaises(ValueError):
            gateway._parse_args("[1,2]")


if __name__ == "__main__":
    unittest.main()
