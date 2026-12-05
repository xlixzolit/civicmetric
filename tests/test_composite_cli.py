"""Unit tests for Composite Index, Sensitivity Analysis, Report Generation, and CLI."""

from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from civicmetric import ModuleScore, compute_composite_index, to_json, to_markdown
from civicmetric.cli import main as cli_main

DEMO_DIR = Path(__file__).resolve().parent.parent / "examples" / "indonesia_public_demo"


class TestCompositeAndCLI(unittest.TestCase):
    def test_composite_ignores_zero_completeness_and_runs_sensitivity(self) -> None:
        mods = [
            ModuleScore("technocracy", 85.0, 1.0, (), {}, ("https://s1",)),
            ModuleScore("fiscal", 40.0, 0.8, ("benford_nonconformity",), {}, ("https://s2",)),
            ModuleScore("wealth", 50.0, 0.0, ("no_wealth_records",), {}, ()),
        ]
        res = compute_composite_index("Test Agency", mods, sensitivity_trials=50)
        self.assertGreater(res.composite_score, 40.0)
        self.assertLess(res.composite_score, 85.0)
        self.assertGreater(res.confidence_score, 50.0)
        self.assertEqual(res.sensitivity["trials"], 50)

        md = to_markdown(res)
        self.assertIn("# CivicMetric Audit Report: Test Agency", md)
        self.assertIn("https://s1", md)
        parsed = json.loads(to_json(res))
        self.assertEqual(parsed["entity_name"], "Test Agency")

    def test_cli_audit_and_fiscal_demo_files(self) -> None:
        bundle_path = DEMO_DIR / "agency_bundle.json"
        csv_path = DEMO_DIR / "budget_sample.csv"

        buf = StringIO()
        with patch("sys.stdout", buf):
            rc = cli_main(["audit", str(bundle_path), "--format", "json"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(len(payload["module_scores"]), 6)
        self.assertGreater(payload["confidence_score"], 75.0)

        buf2 = StringIO()
        with patch("sys.stdout", buf2):
            rc2 = cli_main(["fiscal", str(csv_path), "--entity", "Demo CSV", "--format", "markdown"])
        self.assertEqual(rc2, 0)
        self.assertIn("# CivicMetric Audit Report: Demo CSV", buf2.getvalue())


if __name__ == "__main__":
    unittest.main()
