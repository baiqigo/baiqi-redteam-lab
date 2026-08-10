"""Regression tests for the portable MCP stdio launcher."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts" / "misc"
sys.path.insert(0, str(SCRIPTS))

import mcp_stdio_launcher as launcher  # noqa: E402


class McpStdioLauncherTests(unittest.TestCase):
    def test_workspace_root_is_repository_not_calling_directory(self) -> None:
        with patch.dict(os.environ, {"OPEN_TGTYLAB_ROOT": "."}, clear=False):
            self.assertEqual(launcher._workspace_root(), ROOT)

    def test_builds_managed_python_commands_for_hunter_and_kali(self) -> None:
        with patch.dict(os.environ, {"HUNTER_MCP_SURFACE": "compact"}, clear=False):
            hunter = launcher.build_command("hunter")
        kali = launcher.build_command("kali")
        self.assertTrue(hunter)
        self.assertTrue(kali)
        # Default surface is the compact catalog gateway (keeps backend tools,
        # advertises only catalog/run to stay under model tool caps).
        self.assertEqual(Path(hunter[-1]).name, "hunter_mcp_compact_gateway.py")
        self.assertEqual(Path(kali[-1]).name, "kali_docker_mcp.py")
        # The installed virtualenv is preferred over uv's cold-start resolver.
        self.assertNotEqual(hunter[0], "uv")
        self.assertNotEqual(kali[0], "uv")

    def test_hunter_full_surface_uses_raw_mcp_server(self) -> None:
        with patch.dict(os.environ, {"HUNTER_MCP_SURFACE": "full"}, clear=False):
            hunter = launcher.build_command("hunter")
        self.assertEqual(Path(hunter[-1]).name, "mcp_server.py")

    def test_probe_bypasses_proxy_and_accepts_http_success(self) -> None:
        response = MagicMock()
        response.status = 200
        response.__enter__.return_value = response
        opener = MagicMock()
        opener.open.return_value = response
        with patch.object(launcher.urllib.request, "build_opener", return_value=opener) as build:
            available, reason = launcher._probe_burp("http://127.0.0.1:9876", timeout=0.01)
        self.assertTrue(available)
        self.assertEqual(reason, "HTTP 200")
        build.assert_called_once()
        opener.open.assert_called_once()

    def test_probe_classifies_connection_failure(self) -> None:
        opener = MagicMock()
        opener.open.side_effect = OSError("connection refused")
        with patch.object(launcher.urllib.request, "build_opener", return_value=opener):
            available, reason = launcher._probe_burp("http://127.0.0.1:9876", timeout=0.01)
        self.assertFalse(available)
        self.assertIn("OSError", reason)

    def test_supports_jsonl_and_content_length_input(self) -> None:
        line_message = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
        framed_message = {"jsonrpc": "2.0", "id": 2, "method": "ping"}
        payload = json.dumps(framed_message, separators=(",", ":")).encode()
        stream = io.BytesIO(
            json.dumps(line_message).encode() + b"\n"
            + f"Content-Length: {len(payload)}\r\n\r\n".encode()
            + payload
        )
        messages = list(launcher._iter_messages(stream))
        self.assertEqual(messages, [(line_message, False), (framed_message, True)])

    def test_burp_offline_fallback_is_a_valid_mcp_server(self) -> None:
        init = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
        }
        tools = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
        env = os.environ.copy()
        env["OPEN_TGTYLAB_ROOT"] = str(ROOT)
        env["BURP_MCP_SSE_URL"] = "http://127.0.0.1:1"
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / "mcp_stdio_launcher.py"), "burp"],
            input=json.dumps(init) + "\n" + json.dumps(tools) + "\n",
            text=True,
            capture_output=True,
            cwd=ROOT,
            env=env,
            timeout=10,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        responses = [json.loads(line) for line in completed.stdout.splitlines() if line.strip()]
        self.assertEqual(responses[0]["result"]["serverInfo"]["name"], "burp_mcp_degraded")
        self.assertEqual(responses[1]["result"]["tools"][0]["name"], "burp_status")


if __name__ == "__main__":
    unittest.main()
