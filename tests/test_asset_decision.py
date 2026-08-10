"""Tests for offline asset ownership triage and next-action planning."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MCP_ROOT = ROOT / "tools" / "skills" / "mcp" / "KaliDockerMCP"
sys.path.insert(0, str(MCP_ROOT))

from asset_decision import decide_assets, decide_text, normalize_asset, normalize_host  # noqa: E402


class AssetDecisionTests(unittest.TestCase):
    def test_normalizes_hosts_and_urls(self) -> None:
        self.assertEqual(normalize_host("HTTPS://Api.Example.COM:443/path"), "api.example.com")
        self.assertEqual(normalize_asset("https://Api.Example.COM/"), "https://api.example.com")
        self.assertEqual(normalize_asset("api.example.com."), "api.example.com")

    def test_owned_domain_confirmed_and_deduplicated(self) -> None:
        result = decide_assets([
            {"asset": "https://API.Example.com/", "source": "subfinder", "live": True, "status": 401, "technology": ["GraphQL"]},
            {"asset": "api.example.com", "source": "httpx", "ports": [443]},
        ], owned_domains=["example.com"])
        self.assertEqual(result["summary"]["input_records"], 2)
        self.assertEqual(result["summary"]["unique_assets"], 1)
        item = result["ranked_assets"][0]
        self.assertEqual(item["ownership"], "confirmed")
        self.assertEqual(item["record_count"], 2)
        self.assertIn("discover_parameters_and_api_surface", {a["action"] for a in item["next_actions"]})

    def test_collision_soft404_and_scope_are_not_active(self) -> None:
        result = decide_assets([
            {"asset": "other.example.net", "collision": True, "live": True},
            {"asset": "legacy.example.com", "soft_404": True, "status": 200},
            {"asset": "out.example.com", "scope": "out"},
        ], owned_domains=["example.com"])
        by_asset = {x["asset"]: x for x in result["ranked_assets"]}
        self.assertEqual(by_asset["other.example.net"]["ownership"], "brand_collision")
        self.assertEqual(by_asset["legacy.example.com"]["ownership"], "soft_404")
        self.assertEqual(by_asset["out.example.com"]["ownership"], "out_of_scope")
        actions = {(a["asset"], a["action"]) for a in result["next_actions"]}
        self.assertIn(("other.example.net", "quarantine_collision"), actions)
        self.assertIn(("out.example.com", "exclude_from_active_testing"), actions)

    def test_jsonl_and_invalid_input(self) -> None:
        result = decide_text('{"asset":"a.example.com"}\n{"asset":"b.example.com","owned":true}')
        self.assertEqual(result["summary"]["input_records"], 2)
        with self.assertRaisesRegex(ValueError, "invalid JSONL"):
            decide_text('{"asset":"ok"}\nnot-json')

    def test_cli_round_trip(self) -> None:
        payload = json.dumps([{"asset": "api.example.com", "owned": True, "live": True}])
        completed = subprocess.run(
            [sys.executable, str(MCP_ROOT / "asset_decision.py"), "--owned-domain", "example.com"],
            input=payload,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        output = json.loads(completed.stdout)
        self.assertEqual(output["ranked_assets"][0]["ownership"], "confirmed")


if __name__ == "__main__":
    unittest.main()
