"""Unit tests for civicmetric v0.2 econometric, causal, graph, composite & OCDS upgrades."""

from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from civicmetric import (
    FiscalTransaction,
    ModuleScore,
    PolicyProgram,
    RelationEdge,
    analyze_bipartite_procurement_graph,
    benford_second_digit_test,
    build_adjacency,
    compute_composite_index,
    detect_communities_label_propagation,
    detect_threshold_bunching,
    difference_in_differences,
    evaluate_fiscal_audit,
    evaluate_network_risk,
    evaluate_policies,
    last_two_digits_rounding_test,
    load_ocds_releases,
)
from civicmetric.cli import load_fiscal_csv, main as cli_main

OCDS_SAMPLE = (
    Path(__file__).resolve().parent.parent
    / "examples"
    / "indonesia_public_demo"
    / "ocds_sample.json"
)


class TestV02Upgrades(unittest.TestCase):
    def test_threshold_bunching_single_bid_short_window_and_rounding(self) -> None:
        txs = [
            FiscalTransaction(
                f"T{i}",
                "Agency",
                "West Java",
                "works",
                195_000_000.0 + i * 1_000_000.0,
                3 + i,
                "V1",
                199_000_000.0,
                bidder_count=1,
                registered_bidders=8,
                submission_days=2,
                source_url="https://lpse.go.id",
            )
            for i in range(4)
        ]
        bunch = detect_threshold_bunching(txs)
        self.assertEqual(len(bunch), 1)
        self.assertEqual(bunch[0]["threshold"], 200_000_000.0)

        res = evaluate_fiscal_audit(txs)
        self.assertTrue(any("threshold_bunching_below_200000000" in f for f in res.flags))
        self.assertTrue(any("high_single_bidding" in f for f in res.flags))
        self.assertTrue(any("bidder_participation_dropoff" in f for f in res.flags))
        self.assertTrue(any("short_submission_window" in f for f in res.flags))

        # Aggregate data skips Benford penalty
        agg_res = evaluate_fiscal_audit(txs, data_granularity="aggregate")
        self.assertIn("benford_skipped_aggregate_data", agg_res.flags)

        # Second digit and last-two-digits rounding tests
        d2 = benford_second_digit_test([100.0 * (1.07**i) for i in range(120)])
        self.assertEqual(d2["n"], 120)
        rnd = last_two_digits_rounding_test([100_000_000.0] * 12)
        self.assertTrue(rnd["flagged"])

    def test_geometric_mean_and_hard_veto_cap(self) -> None:
        mods = [
            ModuleScore("policy", 95.0, 1.0, (), {}, ()),
            ModuleScore("technocracy", 90.0, 1.0, (), {}, ()),
            ModuleScore("background", 18.0, 1.0, ("O1:legal_conviction(2024)",), {}, ()),
        ]
        res = compute_composite_index("Veto Test", mods, aggregation="geometric")
        self.assertLess(res.geometric_score, res.linear_score)
        self.assertEqual(res.risk_tier, "elevated_risk")
        self.assertTrue(any("legal_conviction" in r for r in res.veto_reasons))

    def test_policy_goodhart_guard_and_did(self) -> None:
        did_pos = difference_in_differences(10.0, 22.0, 10.0, 14.0, higher_is_better=True)
        self.assertEqual(did_pos, 8.0)

        # Lower-is-better (e.g. poverty rate drops more in treated region)
        did_pov = difference_in_differences(15.0, 10.0, 15.0, 14.0, higher_is_better=False)
        self.assertEqual(did_pov, 4.0)

        admin_prog = PolicyProgram(
            "ADM1",
            "Budget Absorption (%)",
            "Inst",
            100.0,
            99.0,
            100.0,
            99.0,
            metric_type="administrative_output",
            source_url="https://x",
        )
        res_admin = evaluate_policies([admin_prog])
        self.assertLessEqual(res_admin.score, 80.0)
        self.assertTrue(any("goodhart_guard" in f for f in res_admin.flags))

        did_neg_prog = PolicyProgram(
            "DID1",
            "Road Quality",
            "Inst",
            100.0,
            95.0,
            80.0,
            65.0,
            baseline_metric=60.0,
            control_baseline_metric=60.0,
            control_actual_metric=75.0,
            metric_type="independent_outcome",
            source_url="https://x",
        )
        res_did = evaluate_policies([did_neg_prog])
        self.assertTrue(any("negative_did_causal_effect" in f for f in res_did.flags))

    def test_bipartite_lockin_communities_and_revolving_door(self) -> None:
        txs = [
            FiscalTransaction("B1", "Agency-X", "R", "works", 500.0, 2, "VND-A", source_url="https://x"),
            FiscalTransaction("B2", "Agency-X", "R", "works", 400.0, 5, "VND-A", source_url="https://x"),
            FiscalTransaction("B3", "Agency-X", "R", "works", 100.0, 8, "VND-B", source_url="https://x"),
        ]
        bip = analyze_bipartite_procurement_graph(txs)
        self.assertEqual(len(bip["exclusive_lockin_buyers"]), 1)
        self.assertEqual(bip["exclusive_lockin_buyers"][0]["top_vendor"], "VND-A")

        edges = [
            RelationEdge("O1", "VND-A", "REVOLVING_DOOR", 1.0, "https://x"),
            RelationEdge("O1", "O2", "FAMILY", 1.0, "https://x"),
            RelationEdge("O2", "VND-A", "VENDOR_LINK", 1.0, "https://x"),
        ]
        comms = detect_communities_label_propagation(build_adjacency(edges))
        self.assertGreaterEqual(len(comms), 1)
        net = evaluate_network_risk(edges, ["O1", "O2"], ["VND-A"])
        self.assertIn("O1:direct_revolving_door_to_VND-A", net.flags)

    def test_ocds_adapter_and_cli(self) -> None:
        txs = load_ocds_releases(OCDS_SAMPLE)
        self.assertEqual(len(txs), 3)
        self.assertEqual(txs[0].bidder_count, 1)
        self.assertEqual(txs[0].submission_days, 3)

        buf = StringIO()
        with patch("sys.stdout", buf):
            rc = cli_main(["ocds", str(OCDS_SAMPLE), "--entity", "OCDS Demo", "--format", "json"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["entity_name"], "OCDS Demo")
        self.assertEqual(payload["risk_tier"], "high_risk")
        self.assertTrue(len(payload["veto_reasons"]) >= 1)

    def test_csv_v02_columns_bipartite_integration_and_cli_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            csv_file = tmp_dir / "proc.csv"
            csv_file.write_text(
                "tx_id,institution,region,category,amount,month,vendor_id,hps_estimate,bidder_count,registered_bidders,submission_days,procurement_method,source_url\n"
                "C1,Dinas-A,Jabar,works,Rp 196.000.000,11,VND-LOCK,Rp 198.000.000,1,9,2,pengadaan_langsung,https://lpse\n"
                "C2,Dinas-A,Jabar,works,Rp 197.000.000,12,VND-LOCK,Rp 199.000.000,1,8,3,pengadaan_langsung,https://lpse\n",
                encoding="utf-8",
            )
            txs = load_fiscal_csv(csv_file)
            self.assertEqual(txs[0].bidder_count, 1)
            self.assertEqual(txs[0].registered_bidders, 9)
            self.assertEqual(txs[0].submission_days, 2)
            self.assertEqual(txs[0].procurement_method, "pengadaan_langsung")

            # Bipartite lock-in activates network module even with zero manual edges
            net_mod = evaluate_network_risk([], ["OFF-1"], ["VND-LOCK"], transactions=txs)
            self.assertGreater(net_mod.completeness, 0.0)
            self.assertTrue(any("bipartite_supplier_lockin" in f for f in net_mod.flags))

            # CLI -o / --output writes file cleanly
            out_md = tmp_dir / "report.md"
            rc = cli_main(["fiscal", str(csv_file), "--entity", "Dinas-A", "-o", str(out_md)])
            self.assertEqual(rc, 0)
            self.assertIn("# CivicMetric Audit Report: Dinas-A", out_md.read_text(encoding="utf-8"))

            # CLI --version exits 0
            vbuf = StringIO()
            with patch("sys.stdout", vbuf):
                with self.assertRaises(SystemExit) as cm:
                    cli_main(["--version"])
            self.assertEqual(cm.exception.code, 0)
            from civicmetric import __version__

        self.assertIn(f"civicmetric {__version__}", vbuf.getvalue())

    def test_thin_market_3t_hhi_calibration_prevents_false_positive_veto(self) -> None:
        # 2 local contractors splitting work 50/50 -> raw HHI = 5000, but normalized excess HHI = 0
        txs = [
            FiscalTransaction("R1", "Remote-Kab", "Papua", "works", 195_000_000.0, 3, "V1", source_url="https://x"),
            FiscalTransaction("R2", "Remote-Kab", "Papua", "works", 196_000_000.0, 5, "V2", source_url="https://x"),
            FiscalTransaction("R3", "Remote-Kab", "Papua", "works", 197_000_000.0, 7, "V1", source_url="https://x"),
            FiscalTransaction("R4", "Remote-Kab", "Papua", "works", 198_000_000.0, 9, "V2", source_url="https://x"),
        ]
        mod = evaluate_fiscal_audit(txs, market_context="remote_region", local_supplier_count=2)
        self.assertEqual(mod.details["vendor_hhi"]["level"], "competitive")
        self.assertTrue(any("thin_market_hhi_adjusted" in f for f in mod.flags))
        self.assertFalse(any("high_vendor_concentration" in f for f in mod.flags))
        comp = compute_composite_index("Remote-Kab", [mod])
        self.assertFalse(any("bunching+monopoly" in r for r in comp.veto_reasons))


if __name__ == "__main__":
    unittest.main()
