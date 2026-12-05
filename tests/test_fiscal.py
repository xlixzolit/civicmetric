"""Unit tests for currency parsing and Module 6 (fiscal & procurement audit)."""

import math
import unittest

from civicmetric import (
    FiscalTransaction,
    benford_first_digit_test,
    detect_amount_outliers,
    evaluate_fiscal_audit,
    parse_currency,
    vendor_concentration_hhi,
    year_end_spending_spike,
)


class TestCurrencyParser(unittest.TestCase):
    def test_indonesian_rupiah_formats(self) -> None:
        self.assertEqual(parse_currency("Rp 1.250.000"), 1250000.0)
        self.assertEqual(parse_currency("Rp 1.250.000,50"), 1250000.5)
        self.assertEqual(parse_currency("IDR 45.000.000.000"), 45000000000.0)
        self.assertEqual(parse_currency("1,250,000.75"), 1250000.75)
        self.assertAlmostEqual(parse_currency("1.4413836790102E+14") or 0.0, 1.4413836790102e14)
        self.assertIsNone(parse_currency("-"))
        self.assertIsNone(parse_currency(""))


class TestFiscalAudit(unittest.TestCase):
    def test_benford_conforms_for_log_uniform_series(self) -> None:
        # Powers of 1.07 follow Benford's law closely
        amounts = [100.0 * (1.07**i) for i in range(250)]
        res = benford_first_digit_test(amounts)
        self.assertEqual(res["n"], 250)
        self.assertIn(res["conformity"], {"close_conformity", "acceptable_conformity"})

    def test_benford_flags_fabricated_uniform_digit_nine(self) -> None:
        amounts = [900.0 + i for i in range(60)]
        res = benford_first_digit_test(amounts)
        self.assertEqual(res["conformity"], "nonconformity")
        self.assertGreater(res["mad"], 0.05)

    def test_outlier_detection_and_hhi_and_spike(self) -> None:
        txs = [
            FiscalTransaction("T1", "A", "R", "road", 100.0, 2, "V1", 101.0, "https://x"),
            FiscalTransaction("T2", "A", "R", "road", 105.0, 4, "V1", 106.0, "https://x"),
            FiscalTransaction("T3", "A", "R", "road", 98.0, 6, "V1", 99.0, "https://x"),
            FiscalTransaction("T4", "A", "R", "road", 102.0, 8, "V2", 120.0, "https://x"),
            FiscalTransaction("T5", "A", "R", "road", 101.0, 10, "V1", 102.0, "https://x"),
            FiscalTransaction("T6", "A", "R", "road", 950.0, 12, "V1", 955.0, "https://x"),
        ]
        outliers = detect_amount_outliers(txs)
        self.assertTrue(any(o["tx_id"] == "T6" for o in outliers))

        hhi = vendor_concentration_hhi(txs)
        self.assertEqual(hhi["level"], "highly_concentrated")
        self.assertGreater(hhi["hhi"], 2500.0)

        spike = year_end_spending_spike(txs)
        self.assertGreater(spike["dec_share"], 0.5)

        mod = evaluate_fiscal_audit(txs)
        self.assertLess(mod.score, 60.0)
        self.assertGreater(mod.completeness, 0.5)
        self.assertTrue(any("high_vendor_concentration" in f for f in mod.flags))
        self.assertTrue(any("year_end_spending_spike" in f for f in mod.flags))
        self.assertTrue(any("repeated_thin_hps_saving" in f for f in mod.flags))


if __name__ == "__main__":
    unittest.main()
