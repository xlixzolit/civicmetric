"""Unit tests for the official DJPK Kemenkeu APBD SpreadsheetML (.xls) adapter."""

from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from civicmetric import djpk_lines_to_transactions, evaluate_fiscal_audit, load_djpk_apbd
from civicmetric.cli import main as cli_main

DJPK_SAMPLE = (
    Path(__file__).resolve().parent.parent
    / "examples"
    / "indonesia_public_demo"
    / "djpk_apbd_2024_sample.xls"
)


class TestDJPKAdapter(unittest.TestCase):
    def test_load_and_deduplicate_djpk_apbd_xml(self) -> None:
        lines = load_djpk_apbd(DJPK_SAMPLE)
        self.assertGreaterEqual(len(lines), 20)
        # Ensure duplicate Belanja Pegawai rows were deduplicated
        pegawai_rows = [l for l in lines if l.account.lower() == "belanja pegawai"]
        self.assertEqual(len(pegawai_rows), 1)
        self.assertGreater(pegawai_rows[0].budget_realized, 1e12)

        txs = djpk_lines_to_transactions(lines, region="Provinsi 02 (2024)")
        self.assertGreaterEqual(len(txs), 15)
        mod = evaluate_fiscal_audit(txs)
        self.assertEqual(mod.module, "fiscal")
        self.assertGreater(mod.details["total_amount"], 1e13)

    def test_cli_djpk_subcommand(self) -> None:
        buf = StringIO()
        with patch("sys.stdout", buf):
            rc = cli_main(["djpk", str(DJPK_SAMPLE), "--entity", "APBD 2024 Demo", "--format", "json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["entity_name"], "APBD 2024 Demo")
        self.assertIn("fiscal", data["module_scores"])


if __name__ == "__main__":
    unittest.main()
