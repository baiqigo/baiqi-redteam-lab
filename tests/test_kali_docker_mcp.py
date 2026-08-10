"""Unit tests for the Docker/Kali MCP boundary without requiring a live container."""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MCP_ROOT = ROOT / "tools" / "skills" / "mcp" / "KaliDockerMCP"
sys.path.insert(0, str(MCP_ROOT))

import kali_docker_mcp as kali  # noqa: E402


class KaliDockerMCPTests(unittest.TestCase):
    def test_catalog_contains_installed_additions(self) -> None:
        for name in ("masscan_scan", "amass_enum", "gobuster_dir", "nikto_scan", "bbot_scan", "naabu_scan", "whatweb_fingerprint", "uncover_search", "gowitness_screenshot", "arjun_params", "asnmap_enum"):
            self.assertIn(name, kali.CATALOG)


    def test_asset_decision_tool_is_offline_and_structured(self) -> None:
        payload = json.dumps([
            {"asset": "https://API.Example.com/", "source": "subfinder", "owned": True, "live": True, "status": 401, "technology": ["GraphQL"]},
            {"asset": "api.example.com", "source": "httpx", "ports": [443]},
            {"asset": "example-brand-public.s3.amazonaws.com", "collision": True},
        ])
        result = kali.kali_asset_decide(payload, owned_domains=["example.com"])
        self.assertTrue(result["ok"])
        self.assertEqual(result["summary"]["unique_assets"], 2)
        self.assertEqual(result["ranked_assets"][0]["ownership"], "confirmed")
        self.assertTrue(result["ranked_assets"][0]["next_actions"])
        self.assertEqual(result["ranked_assets"][1]["ownership"], "brand_collision")

    def test_render_keeps_user_input_as_argv_token(self) -> None:
        entry = kali.CATALOG["curl_fetch"]
        argv = kali._render_tool(
            entry,
            {"url": "https://example.invalid/a; id", "flags": "-I --max-time 3"},
        )
        self.assertEqual(argv[0], "curl")
        self.assertIn("https://example.invalid/a; id", argv)
        self.assertNotIn("id", argv)
        self.assertIn("-I", argv)
        self.assertIn("--max-time", argv)

    def test_render_rejects_unknown_and_missing_parameters(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown parameters"):
            kali._render_tool(kali.CATALOG["whois_lookup"], {"target": "example.invalid", "extra": "x"})
        with self.assertRaisesRegex(ValueError, "missing required parameter"):
            kali._render_tool(kali.CATALOG["whois_lookup"], {})

    def test_high_risk_is_blocked_by_default(self) -> None:
        with patch.object(kali, "ALLOW_HIGH_RISK", False):
            result = kali.kali_run("shell_exec", {"command": "id"})
        self.assertFalse(result["ok"])
        self.assertTrue(result["blocked"])

    def test_remote_and_local_transfer_boundaries(self) -> None:
        self.assertEqual(kali._remote_path("/tmp/result.json"), "/tmp/result.json")
        with self.assertRaisesRegex(ValueError, "cannot contain"):
            kali._remote_path("/tmp/../etc/passwd")
        with self.assertRaisesRegex(ValueError, "under"):
            kali._remote_path("/etc/passwd")
        self.assertTrue(kali._allowed_local_output(ROOT / "exports" / "case" / "result.json"))
        self.assertFalse(kali._allowed_local_output(ROOT / "README.md"))

    def test_kali_run_uses_container_exec_and_clamps_timeout(self) -> None:
        seen: dict[str, object] = {}

        def fake_exec(argv: list[str], timeout: int, input_text: str | None = None) -> dict[str, object]:
            seen.update(argv=argv, timeout=timeout, input_text=input_text)
            return {"ok": True, "returncode": 0, "stdout": "ok", "stderr": ""}

        with patch.object(kali, "_container_exec", side_effect=fake_exec):
            result = kali.kali_run(
                "whois_lookup",
                {"target": "example.invalid"},
                timeout_seconds=kali.MAX_TIMEOUT + 100,
                input_text="stdin",
            )
        self.assertTrue(result["ok"])
        self.assertEqual(seen["argv"], ["whois", "example.invalid"])
        self.assertEqual(seen["timeout"], kali.MAX_TIMEOUT)
        self.assertEqual(seen["input_text"], "stdin")

    def test_exec_env_args_default_proxy_overrides_dead_gateway(self) -> None:
        with patch.dict(os.environ, {}, clear=False):
            for key in (
                "KALI_DOCKER_HTTP_PROXY",
                "KALI_DOCKER_NO_PROXY",
                "HTTP_PROXY",
                "HTTPS_PROXY",
                "http_proxy",
                "https_proxy",
                "NO_PROXY",
                "no_proxy",
            ):
                os.environ.pop(key, None)
            args = kali._exec_env_args()
        self.assertIn("-e", args)
        joined = " ".join(args)
        self.assertIn("http_proxy=http://host.docker.internal:17890", joined)
        self.assertIn("HTTPS_PROXY=http://host.docker.internal:17890", joined)
        self.assertIn("NO_PROXY=localhost,127.0.0.1,::1,host.docker.internal", joined)
        self.assertNotIn("172.26.208.1", joined)

    def test_exec_env_args_respects_explicit_disable(self) -> None:
        with patch.dict(os.environ, {"KALI_DOCKER_HTTP_PROXY": ""}, clear=False):
            args = kali._exec_env_args()
        joined = " ".join(args)
        self.assertIn("http_proxy=", joined)
        self.assertNotIn("host.docker.internal:17890", joined)

    def test_container_exec_injects_proxy_before_container_name(self) -> None:
        seen: dict[str, object] = {}

        def fake_docker(args: list[str], timeout: int = 60, input_text: str | None = None) -> dict[str, object]:
            seen.update(args=args, timeout=timeout, input_text=input_text)
            return {"ok": True, "returncode": 0, "stdout": "", "stderr": ""}

        with patch.object(kali, "_docker", side_effect=fake_docker):
            with patch.dict(os.environ, {"KALI_DOCKER_HTTP_PROXY": "http://host.docker.internal:17890"}, clear=False):
                result = kali._container_exec(["curl", "-I", "https://example.invalid"], timeout=12)
        self.assertTrue(result["ok"])
        args = seen["args"]
        assert isinstance(args, list)
        self.assertEqual(args[0], "exec")
        self.assertIn(kali.CONTAINER, args)
        container_idx = args.index(kali.CONTAINER)
        # All -e pairs must appear before the container name so docker applies them.
        e_indices = [i for i, token in enumerate(args) if token == "-e"]
        self.assertTrue(e_indices)
        self.assertTrue(all(i < container_idx for i in e_indices))
        self.assertEqual(args[container_idx + 1 :], ["curl", "-I", "https://example.invalid"])


if __name__ == "__main__":
    unittest.main()
