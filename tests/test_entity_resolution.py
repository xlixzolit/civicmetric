"""Unit tests for Roadmap #1: Entity Resolution (official & company canonicalization)."""

import unittest

from civicmetric import (
    FiscalTransaction,
    canonicalize_transactions_vendors,
    entity_similarity,
    normalize_company_name,
    normalize_person_name,
    resolve_entities,
    vendor_concentration_hhi,
)


class TestEntityResolution(unittest.TestCase):
    def test_company_and_person_normalization(self) -> None:
        self.assertEqual(normalize_company_name("PT. Mitra Utama (Persero) Tbk."), "mitra utama")
        self.assertEqual(normalize_company_name("CV MITRA UTAMA"), "mitra utama")
        self.assertEqual(
            normalize_person_name("Prof. Dr. H. Budi Santoso, S.H., M.H."),
            "budi santoso",
        )
        self.assertEqual(
            entity_similarity("PT. Karya Mandiri Tbk", "KARYA MANDIRI", "company"),
            1.0,
        )
        self.assertGreater(
            entity_similarity("Dr. Natalius Pigai, S.I.P.", "Natalius Pigai", "person"),
            0.95,
        )

    def test_resolve_entities_unifies_disguised_vendor_monopoly(self) -> None:
        txs = [
            FiscalTransaction("T1", "Dinas-A", "Jabar", "works", 100.0, 2, "PT. Mitra Utama"),
            FiscalTransaction("T2", "Dinas-A", "Jabar", "works", 100.0, 4, "PT Mitra Utama Tbk"),
            FiscalTransaction("T3", "Dinas-A", "Jabar", "works", 100.0, 6, "MITRA UTAMA"),
            FiscalTransaction("T4", "Dinas-A", "Jabar", "works", 100.0, 8, "CV Lain"),
        ]
        # Before resolution: looks like 4 different vendors (HHI = 2500)
        hhi_before = vendor_concentration_hhi(txs)
        self.assertEqual(hhi_before["vendor_count"], 4)

        unified, mapping = canonicalize_transactions_vendors(txs)
        hhi_after = vendor_concentration_hhi(unified)
        # After resolution: 2 real vendors (75% vs 25% -> HHI = 6250)
        self.assertEqual(hhi_after["vendor_count"], 2)
        self.assertGreater(hhi_after["hhi"], 6000.0)
        self.assertEqual(mapping["PT. Mitra Utama"], mapping["PT Mitra Utama Tbk"])

    def test_resolve_person_variants(self) -> None:
        res = resolve_entities(
            ["Prof. Dr. H. Sufmi Dasco Ahmad, S.H., M.H.", "Sufmi Dasco Ahmad", "Mugiyanto, M.A.P."],
            entity_type="person",
        )
        self.assertEqual(len(res["clusters"]), 2)
        self.assertEqual(
            res["mapping"]["Prof. Dr. H. Sufmi Dasco Ahmad, S.H., M.H."],
            "Sufmi Dasco Ahmad",
        )


if __name__ == "__main__":
    unittest.main()
