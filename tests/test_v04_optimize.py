"""Tests for Roadmap #5: Optimal Audit Allocation (0/1 Knapsack) & Budget Reallocation Simulator."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from civicmetric import (
    AuditCandidate,
    optimize_audit_allocation,
    simulate_budget_reallocation,
)
from civicmetric.cli import main as cli_main


class TestMathematicalOptimization(unittest.TestCase):
    def test_exact_knapsack_beats_naive_greedy(self) -> None:
        # Classic knapsack trap: A has highest ratio (10/6=1.67) but B+C (7+7=14 > 10) fits 10 hours exactly
        candidates = [
            AuditCandidate("P-A", value=1_000_000_000.0, risk_score=100.0, audit_hours=6),
            AuditCandidate("P-B", value=700_000_000.0, risk_score=100.0, audit_hours=5),
            AuditCandidate("P-C", value=700_000_000.0, risk_score=100.0, audit_hours=5),
        ]
        plan = optimize_audit_allocation(candidates, max_hours=10)
        self.assertEqual(plan["solver"], "exact_01_knapsack_dp")
        self.assertEqual(plan["hours_used"], 10)
        selected_ids = {p["project_id"] for p in plan["selected_projects"]}
        self.assertEqual(selected_ids, {"P-B", "P-C"})
        self.assertEqual(plan["total_expected_risk_value"], 1_400_000_000.0)

    def test_budget_reallocation_simulator_computes_gain(self) -> None:
        budget = {
            "belanja_pegawai": 500_000_000_000.0,
            "belanja_modal": 200_000_000_000.0,
            "belanja_barang": 300_000_000_000.0,
        }
        sim = simulate_budget_reallocation(
            budget,
            shift_from="belanja_pegawai",
            shift_to="belanja_modal",
            shift_pct=0.10,
        )
        self.assertEqual(sim["amount_shifted"], 50_000_000_000.0)
        self.assertEqual(sim["before_shares_pct"]["belanja_pegawai"], 50.0)
        self.assertEqual(sim["after_shares_pct"]["belanja_pegawai"], 45.0)
        self.assertEqual(sim["after_shares_pct"]["belanja_modal"], 25.0)
        self.assertGreater(sim["estimated_output_gain"], 0.0)

    def test_cli_optimize_subcommand(self) -> None:
        csv_text = (
            "kode_paket,satker,kategori,hps,nilai_kontrak,metode,lama_pemasukan_hari\n"
            "OPT-1,Dinas PU,jalan,198000000,197000000,Pengadaan Langsung,2\n"
            "OPT-2,Dinas PU,jalan,196000000,195000000,Pengadaan Langsung,2\n"
            "OPT-3,Dinas PU,jembatan,1500000000,1490000000,Tender,2\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "packages.csv"
            p.write_text(csv_text, encoding="utf-8")
            out_json = Path(tmp) / "plan.json"
            rc = cli_main(["optimize", str(p), "--max-hours", "12", "--format", "json", "-o", str(out_json)])
            self.assertEqual(rc, 0)
            plan = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(plan["solver"], "exact_01_knapsack_dp")
            self.assertLessEqual(plan["hours_used"], 12)
            self.assertGreater(len(plan["selected_projects"]), 0)


if __name__ == "__main__":
    unittest.main()
