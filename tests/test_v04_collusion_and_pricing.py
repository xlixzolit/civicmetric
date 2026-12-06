"""Tests for Roadmap #3: Bid-Rotation Cartel Detector and Unit-Price Reference Benchmark."""

from __future__ import annotations

import unittest

from civicmetric import (
    FiscalTransaction,
    benchmark_unit_prices,
    detect_bid_rotation,
    evaluate_fiscal_audit,
)


class TestCollusionAndPriceBenchmark(unittest.TestCase):
    def test_detect_bid_rotation_flags_3_vendor_cartel_ring(self) -> None:
        # Three vendors repeatedly co-bid and take turns winning (A -> B -> C -> A -> B -> C)
        ring = ("PT-ALPHA", "PT-BETA", "PT-GAMMA")
        txs = [
            FiscalTransaction(
                tx_id=f"T-{i}",
                institution="Dinas PU",
                region="Sample",
                category="road",
                amount=500_000_000.0,
                month=i,
                vendor_id=ring[(i - 1) % 3],
                co_bidders=ring,
                source_url="https://lpse.example.go.id/",
            )
            for i in range(1, 7)
        ]

        res = detect_bid_rotation(txs)
        self.assertTrue(res["flagged"])
        self.assertEqual(len(res["suspect_rings"]), 1)
        suspect = res["suspect_rings"][0]
        self.assertEqual(suspect["vendors"], ["PT-ALPHA", "PT-BETA", "PT-GAMMA"])
        self.assertEqual(suspect["rotation_rate"], 1.0)

        audit = evaluate_fiscal_audit(txs)
        self.assertTrue(any("bid_rotation_cartel_signal" in f for f in audit.flags))

    def test_detect_bid_rotation_ignores_non_rotating_single_winner(self) -> None:
        # PT-ALPHA wins every time (no turn-taking rotation; handled by HHI instead)
        txs = [
            FiscalTransaction(
                tx_id=f"T-{i}",
                institution="Dinas PU",
                region="Sample",
                category="road",
                amount=500_000_000.0,
                month=i,
                vendor_id="PT-ALPHA",
                co_bidders=("PT-ALPHA", "PT-BETA"),
            )
            for i in range(1, 6)
        ]
        res = detect_bid_rotation(txs)
        self.assertFalse(res["flagged"])

    def test_benchmark_unit_prices_historical_median_and_external_reference(self) -> None:
        txs = [
            FiscalTransaction("U-1", "Dinas Kes", "Sample", "laptop", 10_000_000, 1, "V1", unit_price=10_000_000),
            FiscalTransaction("U-2", "Dinas Kes", "Sample", "laptop", 10_200_000, 2, "V2", unit_price=10_200_000),
            FiscalTransaction("U-3", "Dinas Kes", "Sample", "laptop", 9_900_000, 3, "V3", unit_price=9_900_000),
            FiscalTransaction("U-4", "Dinas Kes", "Sample", "laptop", 10_100_000, 4, "V4", unit_price=10_100_000),
            # Inflated +90% markup
            FiscalTransaction("U-5", "Dinas Kes", "Sample", "laptop", 19_000_000, 5, "V5", unit_price=19_000_000),
        ]

        res = benchmark_unit_prices(txs)
        self.assertTrue(res["flagged"])
        self.assertEqual(len(res["anomalies"]), 1)
        self.assertEqual(res["anomalies"][0]["tx_id"], "U-5")
        self.assertGreater(res["anomalies"][0]["markup_pct"], 80.0)

        # External e-Katalog reference price mode (even with < 3 items)
        ext_res = benchmark_unit_prices(
            [FiscalTransaction("U-9", "Dinas Kes", "Sample", "aspal_ton", 3_000_000, 6, "V9", unit_price=2_500_000)],
            reference_prices={"aspal_ton": 1_500_000.0},
        )
        self.assertTrue(ext_res["flagged"])
        self.assertEqual(ext_res["anomalies"][0]["tx_id"], "U-9")

        audit = evaluate_fiscal_audit(txs)
        self.assertTrue(any("unit_price_markup_anomaly" in f for f in audit.flags))


if __name__ == "__main__":
    unittest.main()
