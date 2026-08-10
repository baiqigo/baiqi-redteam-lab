import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "online"))

from build_surface_graph import build_graph
from hypothesis_engine import generate_hypotheses
from next_pivot import next_pivot, rank_entrypoints
from response_diff import classify_response, compare_responses


class OnlineReverseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / "cases" / "2026-08-09-fafaapi-ctf" / "state.json"
        cls.state = json.loads(path.read_text(encoding="utf-8"))

    def test_response_taxonomy_distinguishes_rate_limit_and_framework(self):
        rate = classify_response({"status": 429, "body": {"errmsg": "请求过于频繁"}})
        spring = classify_response({"status_code": 404, "body_fingerprint": "Spring Boot Whitelabel Error Page"})
        self.assertEqual(rate["response_class"], "rate_limit")
        self.assertEqual(spring["response_class"], "framework_error")

    def test_difference_marks_rate_limit_as_blocked_information(self):
        result = compare_responses({"status": 200, "body": {"valid": False}}, {"status": 429, "body": {"errmsg": "请求过于频繁"}})
        self.assertTrue(result["changed"])
        self.assertEqual(result["information_quality"], "blocked")

    def test_fafaapi_graph_has_endpoints_and_parameters(self):
        graph = build_graph(self.state)
        self.assertGreaterEqual(graph["summary"]["endpoint_count"], 5)
        self.assertTrue(any(node["id"] == "parameter:/fofaapi:route" for node in graph["nodes"]))
        self.assertTrue(any(edge["kind"] == "auth_hint" for edge in graph["edges"]))

    def test_fafaapi_hypotheses_and_pivot_are_specific(self):
        hypotheses = generate_hypotheses(self.state)
        ids = {item["id"] for item in hypotheses}
        self.assertIn("api-route-handler", ids)
        self.assertIn("same-apex-service", ids)
        self.assertEqual(next_pivot(self.state)["action"], "PIVOT")
        self.assertTrue(rank_entrypoints(self.state)[0]["entrypoint"])


if __name__ == "__main__":
    unittest.main()
