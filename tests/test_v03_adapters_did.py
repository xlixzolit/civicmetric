"""Unit tests for civicmetric v0.3: LPSE/SIRUP adapter, BPS adapter, and Panel DiD."""

from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from civicmetric import (
    bps_series_by_region,
    load_bps_csv,
    load_lpse_procurement,
    panel_difference_in_differences,
)
from civicmetric.cli import main as cli_main

DEMO_DIR = Path(__file__).resolve().parent.parent / "examples" / "indonesia_public_demo"


class TestV03AdaptersAndPanelDiD(unittest.TestCase):
    def test_lpse_csv_and_json_and_cli(self) -> None:
        csv_path = DEMO_DIR / "lpse_sample.csv"
        txs = load_lpse_procurement(csv_path)
        self.assertEqual(len(txs), 4)
        self.assertEqual(txs[0].procurement_method, "pengadaan_langsung")
        self.assertEqual(txs[0].bidder_count, 1)
        self.assertEqual(txs[0].registered_bidders, 9)
        self.assertEqual(txs[0].submission_days, 2)
        self.assertEqual(txs[0].amount, 196_500_000.0)

        # Test JSON input too
        with tempfile.TemporaryDirectory() as tmp:
            jpath = Path(tmp) / "lpse.json"
            jpath.write_text(
                json.dumps(
                    {
                        "data": [
                            {
                                "kode_paket": "P-99",
                                "nama_satker": "Dinas B",
                                "nilai_kontrak": "Rp 195.000.000",
                                "nilai_hps": "Rp 197.000.000",
                                "nama_pemenang": "PT X",
                                "jumlah_peserta": 6,
                                "peserta_menawar": 1,
                                "metode_pemilihan": "E-Purchasing",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            jtxs = load_lpse_procurement(jpath)
            self.assertEqual(len(jtxs), 1)
            self.assertEqual(jtxs[0].procurement_method, "e_katalog")

        # CLI `civicmetric lpse` runs fiscal + bipartite network audit
        buf = StringIO()
        with patch("sys.stdout", buf):
            rc = cli_main(["lpse", str(csv_path), "--entity", "Dinas PUPR X", "--format", "json"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertIn("fiscal", payload["module_scores"])
        self.assertIn("network", payload["module_scores"])
        self.assertEqual(payload["risk_tier"], "high_risk")
        self.assertTrue(any("bipartite_supplier_lockin" in f for f in payload["all_flags"]))

    def test_bps_wide_and_long_csv_and_panel_did(self) -> None:
        bps_path = DEMO_DIR / "bps_poverty_sample.csv"
        rows = load_bps_csv(bps_path, indicator_name="poverty_rate")
        self.assertEqual(len(rows), 8)
        series = bps_series_by_region(rows, indicator="poverty_rate")
        self.assertAlmostEqual(series["Provinsi A (Treated)"][2021], 11.20)

        # Poverty rate: lower_is_better=False -> Treated dropped much faster than Control
        res = panel_difference_in_differences(
            series["Provinsi A (Treated)"],
            series["Provinsi B (Control)"],
            treatment_year=2023,
            higher_is_better=False,
        )
        self.assertTrue(res["parallel_trends_ok"])
        self.assertGreater(res["did_estimate"], 1.5)
        self.assertEqual(res["flags"], ())

        # Parallel trends violation check
        bad_panel = panel_difference_in_differences(
            {2020: 10.0, 2021: 18.0, 2022: 26.0, 2023: 30.0},
            {2020: 10.0, 2021: 10.5, 2022: 11.0, 2023: 11.5},
            treatment_year=2023,
            higher_is_better=True,
            parallel_trend_tolerance=0.10,
        )
        self.assertFalse(bad_panel["parallel_trends_ok"])
        self.assertTrue(any("parallel_trends_violation" in f for f in bad_panel["flags"]))

        # Long tidy CSV format
        with tempfile.TemporaryDirectory() as tmp:
            lpath = Path(tmp) / "bps_long.csv"
            lpath.write_text(
                "provinsi,indikator,tahun,nilai\n"
                "Jawa Barat,IPM,2023,\"74,24\"\n"
                "Jawa Barat,IPM,2024,\"74,92\"\n",
                encoding="utf-8",
            )
            lrows = load_bps_csv(lpath)
            self.assertEqual(len(lrows), 2)
            self.assertAlmostEqual(lrows[1].value, 74.92)

    def test_panel_did_bootstrap_ci(self) -> None:
        sig = panel_difference_in_differences(
            {2020: 70.0, 2021: 70.5, 2022: 71.0, 2023: 76.0, 2024: 77.5},
            {2020: 70.0, 2021: 70.4, 2022: 70.9, 2023: 71.2, 2024: 71.5},
            treatment_year=2023,
            higher_is_better=True,
            bootstrap_samples=300,
        )
        ci = sig["bootstrap_ci"]
        self.assertIsNotNone(ci)
        self.assertTrue(ci["statistically_significant"])
        self.assertGreater(ci["ci_low"], 0.0)

        noisy = panel_difference_in_differences(
            {2020: 70.0, 2021: 74.0, 2022: 68.0, 2023: 71.0, 2024: 70.5},
            {2020: 70.0, 2021: 70.0, 2022: 70.0, 2023: 70.0, 2024: 70.0},
            treatment_year=2023,
            higher_is_better=True,
            bootstrap_samples=300,
        )
        self.assertFalse(noisy["bootstrap_ci"]["statistically_significant"])
        self.assertTrue(any("did_ci_includes_zero" in f for f in noisy["flags"]))


if __name__ == "__main__":
    unittest.main()
