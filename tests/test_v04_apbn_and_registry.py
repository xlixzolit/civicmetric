"""Tests for APBN Kemenkeu adapter and UU KIP individual/official registry adapters."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from civicmetric import (
    apbn_lines_to_transactions,
    evaluate_background,
    evaluate_technocracy,
    evaluate_wealth_delta,
    load_apbn_budget,
    load_lhkpn_records,
    load_lkpp_blacklist,
    load_ma_verdicts,
    load_official_roster,
    summarize_apbn_structure,
    summarize_verifiability,
)
from civicmetric.cli import main as cli_main


class TestV04APBNAndRegistryAdapters(unittest.TestCase):
    def test_apbn_csv_and_structure_summary_and_cli(self) -> None:
        csv_text = (
            "tahun,kementerian_lembaga,jenis_belanja,pagu,realisasi,source_url\n"
            "2024,Kementerian PUPR,Belanja Modal,Rp 100.000.000.000,Rp 92.000.000.000,https://data-apbn.kemenkeu.go.id/pupr\n"
            "2024,Kementerian PUPR,Belanja Pegawai,Rp 20.000.000.000,Rp 19.500.000.000,https://data-apbn.kemenkeu.go.id/pupr\n"
            "2024,Kementerian Sosial,Bantuan Sosial,Rp 80.000.000.000,Rp 78.500.000.000,https://data-apbn.kemenkeu.go.id/kemensos\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "apbn_2024.csv"
            p.write_text(csv_text, encoding="utf-8")

            lines = load_apbn_budget(p)
            self.assertEqual(len(lines), 3)
            self.assertEqual(lines[0].ministry, "Kementerian PUPR")
            self.assertEqual(lines[0].realization_pct, 92.0)

            summary = summarize_apbn_structure(lines)
            self.assertEqual(summary["total_allocated"], 200_000_000_000.0)
            self.assertEqual(summary["total_realized"], 190_000_000_000.0)
            self.assertEqual(summary["overall_realization_pct"], 95.0)
            self.assertGreater(summary["shares_pct"]["belanja_modal"], summary["shares_pct"]["belanja_pegawai"])
            self.assertEqual(summary["by_ministry"][0]["ministry"], "Kementerian PUPR")

            txs = apbn_lines_to_transactions(lines)
            self.assertEqual(len(txs), 3)
            self.assertEqual(summarize_verifiability(txs), {"verified_fiscal": 3})

            out_json = Path(tmp) / "apbn_report.json"
            rc = cli_main(["apbn", str(p), "--entity", "APBN 2024 Sample", "--format", "json", "-o", str(out_json)])
            self.assertEqual(rc, 0)
            payload = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(payload["entity_name"], "APBN 2024 Sample")
            self.assertIn("fiscal", payload["module_scores"])

    def test_lhkpn_multi_year_grouping_verifiability_and_cli(self) -> None:
        csv_text = (
            "official_id,nama,tahun_lapor,total_harta,kas,hutang,penghasilan_tahunan,jabatan,source_url\n"
            "OFF-01,Budi Santoso,2020,Rp 2.000.000.000,Rp 300.000.000,Rp 500.000.000,Rp 400.000.000,Kepala Dinas,https://elhkpn.kpk.go.id/1\n"
            "OFF-01,Budi Santoso,2022,Rp 14.000.000.000,Rp 6.000.000.000,Rp 0,Rp 400.000.000,Kepala Dinas,https://elhkpn.kpk.go.id/2\n"
            "OFF-02,Siti Aminah,2021,Rp 1.500.000.000,Rp 200.000.000,Rp 100.000.000,Rp 350.000.000,Sekretaris,https://elhkpn.kpk.go.id/3\n"
            "OFF-02,Siti Aminah,2023,Rp 1.900.000.000,Rp 250.000.000,Rp 80.000.000,Rp 350.000.000,Sekretaris,https://elhkpn.kpk.go.id/4\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "lhkpn.csv"
            p.write_text(csv_text, encoding="utf-8")

            records = load_lhkpn_records(p)
            self.assertEqual(len(records), 2)
            self.assertEqual(summarize_verifiability(records), {"self_reported": 2})

            budi = next(r for r in records if r.official_id == "OFF-01")
            self.assertEqual(budi.wealth_before, 2_000_000_000.0)
            self.assertEqual(budi.wealth_after, 14_000_000_000.0)
            self.assertEqual(len(budi.snapshots), 2)

            wealth_mod = evaluate_wealth_delta(records)
            self.assertLess(wealth_mod.score, 80.0)
            self.assertTrue(any("OFF-01" in f for f in wealth_mod.flags))

            out_md = Path(tmp) / "lhkpn_report.md"
            rc = cli_main(["lhkpn", str(p), "--entity", "Dinas Sample", "--format", "markdown", "-o", str(out_md)])
            self.assertEqual(rc, 0)
            md_text = out_md.read_text(encoding="utf-8")
            self.assertIn("red-flag screening", md_text.lower())

    def test_lkpp_blacklist_ma_verdicts_and_official_roster(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lkpp_p = Path(tmp) / "lkpp_blacklist.json"
            lkpp_p.write_text(
                json.dumps(
                    [
                        {
                            "nama_penyedia": "PT. Karya Fiktif Jaya",
                            "alasan": "Pemalsuan dokumen penawaran",
                            "nomor_sk": "SK-99/2024",
                            "tahun": 2024,
                            "source_url": "https://inaproc.id/daftar-hitam/99",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            bl_signals = load_lkpp_blacklist(lkpp_p)
            self.assertEqual(len(bl_signals), 1)
            self.assertEqual(bl_signals[0].category, "procurement_blacklist")
            self.assertEqual(bl_signals[0].verifiability, "verified_registry")

            ma_p = Path(tmp) / "ma_verdicts.json"
            ma_p.write_text(
                json.dumps(
                    [
                        {
                            "official_id": "OFF-99",
                            "terdakwa": "Drs. X",
                            "nomor_putusan": "123 K/Pid.Sus/2023",
                            "klasifikasi": "Tindak Pidana Korupsi",
                            "amar": "Terbukti bersalah pidana penjara 4 tahun",
                            "tahun": 2023,
                            "source_url": "https://putusan3.mahkamahagung.go.id/direktori/putusan/123",
                        },
                        {
                            "official_id": "OFF-100",
                            "terdakwa": "Ir. Y",
                            "nomor_putusan": "456 K/Pid.Sus/2023",
                            "klasifikasi": "Tindak Pidana Korupsi",
                            "amar": "Bebas dari segala dakwaan",
                            "tahun": 2023,
                            "source_url": "https://putusan3.mahkamahagung.go.id/direktori/putusan/456",
                        },
                    ]
                ),
                encoding="utf-8",
            )
            ma_signals = load_ma_verdicts(ma_p)
            self.assertEqual(len(ma_signals), 1)
            self.assertEqual(ma_signals[0].official_id, "OFF-99")
            self.assertEqual(ma_signals[0].severity, 1.0)
            self.assertEqual(ma_signals[0].verifiability, "verified_judicial")

            bg_mod = evaluate_background(ma_signals, ["OFF-99"])
            self.assertLess(bg_mod.score, 60.0)
            self.assertTrue(any("legal_conviction" in f for f in bg_mod.flags))

            roster_p = Path(tmp) / "roster.csv"
            roster_p.write_text(
                "official_id,nama,instansi,jabatan,bidang_instansi,bidang_pendidikan,jenjang,tahun_relevan,tahun_karier,source_url\n"
                "OFF-01,Dr. Ratna Dewi,Kementerian Kesehatan,Dirjen,public_health;epidemiology,public_health;epidemiology,S3,15,18,https://kemkes.go.id/profil\n",
                encoding="utf-8",
            )
            profiles = load_official_roster(roster_p)
            self.assertEqual(len(profiles), 1)
            self.assertEqual(profiles[0].education_level, "doctorate")
            self.assertEqual(profiles[0].verifiability, "institutional_roster")

            tech_mod = evaluate_technocracy(profiles)
            self.assertGreater(tech_mod.score, 70.0)

    def test_wealth_entrepreneur_securities_and_multi_year_gap(self) -> None:
        from civicmetric import WealthRecord, WealthSnapshot

        rec = WealthRecord(
            official_id="ENT-01",
            wealth_before=1_200_000_000_000.0,
            wealth_after=1_650_000_000_000.0,
            years_in_office=2.0,
            estimated_official_income_total=800_000_000.0,
            securities_value=1_100_000_000_000.0,
            snapshots=(
                WealthSnapshot(2014, 330_000_000_000.0),
                WealthSnapshot(2023, 1_200_000_000_000.0),
                WealthSnapshot(2025, 1_650_000_000_000.0, securities_value=1_100_000_000_000.0),
            ),
            source_url="https://elhkpn.kpk.go.id/ent01",
        )
        res = evaluate_wealth_delta([rec])
        self.assertGreaterEqual(res.score, 80.0)
        self.assertFalse(any("single_year_wealth_jump" in f for f in res.flags))
        self.assertFalse(any("unexplained_net_inflow" in f for f in res.flags))


if __name__ == "__main__":
    unittest.main()
