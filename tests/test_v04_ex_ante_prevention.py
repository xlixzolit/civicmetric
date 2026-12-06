"""Tests for Roadmap #4: Ex-Ante Corruption Prevention (Pre-Tender & Pre-Appointment Gates)."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from civicmetric import (
    BackgroundSignal,
    FiscalTransaction,
    OfficialProfile,
    RelationEdge,
    screen_pre_appointment,
    screen_pretender_packages,
)
from civicmetric.cli import main as cli_main


class TestExAntePrevention(unittest.TestCase):
    def test_pretender_gate_flags_splitting_short_window_and_inflated_price(self) -> None:
        txs = [
            # Contract splitting below Rp200M + compressed 2-day window -> HOLD
            FiscalTransaction(
                tx_id="RUP-1",
                institution="Dinas Pendidikan",
                region="Sample",
                category="atk",
                amount=195_000_000.0,
                month=3,
                hps_estimate=196_000_000.0,
                submission_days=2,
                procurement_method="pengadaan_langsung",
                source_url="https://sirup.lkpp.go.id/1",
            ),
            FiscalTransaction(
                tx_id="RUP-2",
                institution="Dinas Pendidikan",
                region="Sample",
                category="atk",
                amount=192_000_000.0,
                month=3,
                hps_estimate=193_000_000.0,
                submission_days=7,
                procurement_method="pengadaan_langsung",
                source_url="https://sirup.lkpp.go.id/2",
            ),
            # Healthy open tender -> PASS
            FiscalTransaction(
                tx_id="RUP-3",
                institution="Dinas Pendidikan",
                region="Sample",
                category="gedung",
                amount=1_500_000_000.0,
                month=4,
                hps_estimate=1_500_000_000.0,
                submission_days=14,
                procurement_method="tender",
                unit_price=5_000_000.0,
                source_url="https://sirup.lkpp.go.id/3",
            ),
        ]

        gate = screen_pretender_packages(txs, reference_prices={"gedung": 4_800_000.0})
        self.assertEqual(gate["total_packages"], 3)
        self.assertEqual(gate["hold_count"], 2)
        self.assertEqual(gate["pass_count"], 1)

        by_id = {p["tx_id"]: p for p in gate["packages"]}
        self.assertEqual(by_id["RUP-1"]["decision"], "HOLD")
        self.assertEqual(by_id["RUP-3"]["decision"], "PASS")

    def test_pre_appointment_gate_flags_vendor_conflict_and_passes_clean_expert(self) -> None:
        expert = OfficialProfile(
            official_id="CAND-GOOD",
            name="Dr. Citra",
            institution="Dinas Kesehatan",
            role="Kepala Dinas",
            institution_domains=("public_health", "epidemiology"),
            education_fields=("public_health", "epidemiology"),
            education_level="doctorate",
            relevant_years=14.0,
            total_career_years=16.0,
            source_url="https://dinkes.example.go.id/",
        )
        clean_gate = screen_pre_appointment(
            expert,
            relations=[],
            active_vendors=["VND-MED-1"],
            background_signals=[],
        )
        self.assertEqual(clean_gate["decision"], "PASS")

        conflicted = OfficialProfile(
            official_id="CAND-RISK",
            name="Bapak Z",
            institution="Dinas PU",
            role="PPK",
            institution_domains=("civil_engineering", "infrastructure"),
            education_fields=("literature",),
            education_level="bachelor",
            relevant_years=1.0,
            total_career_years=10.0,
            source_url="https://pu.example.go.id/",
        )
        edges = [
            RelationEdge("CAND-RISK", "VND-ROAD-1", "FAMILY", 1.0, "https://ahu.example.go.id/"),
        ]
        sigs = [
            BackgroundSignal("CAND-RISK", "ethics_sanction", 0.75, "Procurement ethics breach", 2024, "https://inspektorat.example.go.id/"),
        ]
        risk_gate = screen_pre_appointment(
            conflicted,
            relations=edges,
            active_vendors=["VND-ROAD-1"],
            background_signals=sigs,
        )
        self.assertEqual(risk_gate["decision"], "HOLD")
        self.assertEqual(risk_gate["closest_vendor"], "VND-ROAD-1")
        self.assertTrue(any("direct_vendor_conflict_link" in r for r in risk_gate["reasons"]))

    def test_cli_screen_subcommand(self) -> None:
        csv_text = (
            "kode_paket,satker,kategori,hps,nilai_kontrak,metode,lama_pemasukan_hari,source_url\n"
            "SIRUP-1,Dinas PU,jalan,198000000,197000000,Pengadaan Langsung,2,https://sirup.lkpp.go.id/1\n"
            "SIRUP-2,Dinas PU,jalan,196000000,195000000,Pengadaan Langsung,2,https://sirup.lkpp.go.id/2\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "sirup.csv"
            p.write_text(csv_text, encoding="utf-8")
            out_json = Path(tmp) / "gate.json"
            rc = cli_main(["screen", str(p), "--format", "json", "-o", str(out_json)])
            self.assertEqual(rc, 0)
            payload = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(payload["hold_count"], 2)


if __name__ == "__main__":
    unittest.main()
