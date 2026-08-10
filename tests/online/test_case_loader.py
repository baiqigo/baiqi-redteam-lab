import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "online"))

from case_loader import normalize_case
from hypothesis_engine import generate_hypotheses
from next_pivot import next_pivot, rank_entrypoints


class CaseLoaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = ROOT / "cases" / "2026-08-09-fafaapi-ctf" / "state.json"
        cls.state = json.loads(cls.path.read_text(encoding="utf-8"))

    def test_path_inventory_normalizes_to_endpoints(self):
        normalized = normalize_case(self.state, ROOT)
        self.assertGreaterEqual(len(normalized["surface"]["endpoints"]), 5)
        self.assertIn("/fofaapi", normalized["surface"]["parameters"])

    def test_real_case_drives_hypotheses_and_ranking(self):
        hypotheses = generate_hypotheses(self.state, ROOT)
        self.assertIn("api-route-handler", {item["id"] for item in hypotheses})
        ranked = rank_entrypoints(self.state, ROOT)
        self.assertEqual(ranked[0]["entrypoint"], "same-apex:8080/")
        self.assertEqual(next_pivot(self.state, ROOT)["action"], "PIVOT")


if __name__ == "__main__":
    unittest.main()
