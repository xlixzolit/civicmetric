"""Tests for individual-inside-institution screening & roster credential integrity."""

from __future__ import annotations

import unittest

from civicmetric import (
    BackgroundSignal,
    EducationRecord,
    OfficialProfile,
    WealthRecord,
    benchmark_lhkpn_by_peer_group,
    detect_official_vendor_repeat_awards,
    evaluate_technocracy,
    match_officials_to_registries,
)


class TestIndividualsAndRosterIntegrity(unittest.TestCase):
    def test_institution_roster_catches_unaccredited_campus_and_non_degree_members(self) -> None:
        # Leader is S2 from an unaccredited ("antah berantah") campus with no S1 record,
        # and 2 out of 3 members are high_school (non-degree) in a technical agency
        roster = [
            OfficialProfile(
                official_id="LEAD-1",
                name="Kepala Instansi Fiktif",
                institution="Dinas Teknis Fiktif",
                role="Kepala Dinas",
                institution_domains=("civil_engineering",),
                education_fields=("civil_engineering",),
                education_level="master",
                relevant_years=6.0,
                total_career_years=10.0,
                education_records=(
                    EducationRecord(
                        institution_name="Universitas Antah Berantah",
                        program_name="Magister Manajemen",
                        level="master",
                        enrollment_year=2020,
                        accreditation_tier="unaccredited",
                    ),
                ),
                source_url="https://example.go.id/lead1",
            ),
            OfficialProfile(
                official_id="MEM-2",
                name="Anggota Fiktif 2",
                institution="Dinas Teknis Fiktif",
                role="Kepala Seksi",
                institution_domains=("civil_engineering",),
                education_fields=(),
                education_level="high_school",
                relevant_years=2.0,
                total_career_years=8.0,
                source_url="https://example.go.id/mem2",
            ),
            OfficialProfile(
                official_id="MEM-3",
                name="Anggota Fiktif 3",
                institution="Dinas Teknis Fiktif",
                role="Staf Teknis",
                institution_domains=("civil_engineering",),
                education_fields=(),
                education_level="high_school",
                relevant_years=1.0,
                total_career_years=5.0,
                source_url="https://example.go.id/mem3",
            ),
        ]

        mod = evaluate_technocracy(roster)
        comp = mod.details["roster_composition"]
        self.assertEqual(comp["level_distribution"]["high_school"], 2)
        self.assertEqual(comp["accreditation_distribution"]["unaccredited"], 1)
        self.assertTrue(any("missing_undergraduate_record" in f for f in mod.flags))
        self.assertTrue(any("unaccredited_member_credentials" in f for f in mod.flags))
        self.assertTrue(any("high_non_degree_member_share" in f for f in mod.flags))

    def test_cross_registry_matcher_handles_indonesian_titles(self) -> None:
        officials = [
            OfficialProfile(
                official_id="NIP-001",
                name="Dr. Ir. H. Budi Santoso, M.T.",
                institution="Dinas PU",
                role="Kepala Dinas",
                institution_domains=("civil_engineering",),
                source_url="https://pu.example.go.id/",
            )
        ]
        lhkpn = [
            WealthRecord(
                official_id="Budi Santoso",
                wealth_before=2_000_000_000.0,
                wealth_after=3_000_000_000.0,
                years_in_office=2.0,
                estimated_official_income_total=800_000_000.0,
                source_url="https://elhkpn.kpk.go.id/",
            )
        ]
        verdicts = [
            BackgroundSignal(
                official_id="Ir. Budi Santoso",
                category="legal_conviction",
                severity=1.0,
                description="Putusan MA Sample",
                year=2024,
                source_url="https://putusan3.mahkamahagung.go.id/",
            )
        ]
        res = match_officials_to_registries(officials, lhkpn_records=lhkpn, ma_verdicts=verdicts)
        self.assertEqual(res["matched_lhkpn_count"], 1)
        self.assertEqual(res["matched_judicial_count"], 1)

    def test_repeat_award_tracker_and_lhkpn_peer_benchmark(self) -> None:
        awards = [
            {"official_id": "PPK-01", "vendor_id": "PT-FAVORIT", "amount": 500_000_000},
            {"official_id": "PPK-01", "vendor_id": "PT-FAVORIT", "amount": 600_000_000},
            {"official_id": "PPK-01", "vendor_id": "PT-FAVORIT", "amount": 700_000_000},
            {"official_id": "PPK-01", "vendor_id": "PT-LAIN", "amount": 200_000_000},
        ]
        rep = detect_official_vendor_repeat_awards(awards)
        self.assertTrue(rep["flagged"])
        self.assertEqual(rep["alerts"][0]["official_id"], "PPK-01")
        self.assertEqual(rep["alerts"][0]["top_vendor"], "PT-FAVORIT")

        recs = [
            WealthRecord("E1", 1_000_000_000, 1_150_000_000, 2.0, 700_000_000, peer_group="eselon_2"),
            WealthRecord("E2", 1_200_000_000, 1_400_000_000, 2.0, 700_000_000, peer_group="eselon_2"),
            WealthRecord("E3", 1_100_000_000, 1_280_000_000, 2.0, 700_000_000, peer_group="eselon_2"),
            # Outlier: 3x in 2 years (+73%/yr vs ~7.5%/yr peer median)
            WealthRecord("E4", 1_000_000_000, 3_000_000_000, 2.0, 700_000_000, peer_group="eselon_2"),
        ]
        bench = benchmark_lhkpn_by_peer_group(recs)
        self.assertTrue(bench["flagged"])
        self.assertEqual(len(bench["outliers"]), 1)
        self.assertEqual(bench["outliers"][0]["official_id"], "E4")


if __name__ == "__main__":
    unittest.main()
