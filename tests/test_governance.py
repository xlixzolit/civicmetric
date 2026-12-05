"""Unit tests for Modules 1-5 (technocracy, policy, network, background, wealth)."""

import unittest

from civicmetric import (
    BackgroundSignal,
    EducationRecord,
    OfficialProfile,
    PolicyProgram,
    RelationEdge,
    WealthRecord,
    WealthSnapshot,
    brandes_betweenness_centrality,
    build_adjacency,
    compute_cagr,
    compute_unexplained_inflow,
    detect_conflict_triangles,
    evaluate_background,
    evaluate_network_risk,
    evaluate_policies,
    evaluate_technocracy,
    evaluate_wealth_delta,
    shortest_path_distance,
    weighted_risk_distance,
)


class TestGovernanceModules(unittest.TestCase):
    def test_technocracy_fit_distinguishes_expert_vs_mismatch(self) -> None:
        expert = OfficialProfile(
            official_id="E1",
            name="Expert",
            institution="Health",
            role="Director",
            institution_domains=("medicine", "epidemiology"),
            education_fields=("medicine", "epidemiology"),
            education_level="doctorate",
            relevant_years=12.0,
            total_career_years=14.0,
            source_url="https://example.go.id/e1",
        )
        mismatch = OfficialProfile(
            official_id="M1",
            name="Mismatch",
            institution="Health",
            role="Head",
            institution_domains=("medicine", "epidemiology"),
            education_fields=("hospitality",),
            education_level="bachelor",
            relevant_years=0.5,
            total_career_years=10.0,
            source_url="https://example.go.id/m1",
        )
        s_exp = evaluate_technocracy([expert])
        s_mis = evaluate_technocracy([mismatch])
        self.assertGreater(s_exp.score, 90.0)
        self.assertLess(s_mis.score, 25.0)
        self.assertIn("M1:non_technocratic_mismatch", s_mis.flags)

    def test_technocracy_time_aligned_program_ranking(self) -> None:
        top_uni = OfficialProfile(
            official_id="T1",
            name="Top Grad",
            institution="Finance",
            role="Director",
            institution_domains=("economics", "public_finance"),
            education_fields=("economics",),
            education_level="bachelor",
            relevant_years=8.0,
            total_career_years=10.0,
            education_records=(
                EducationRecord(
                    institution_name="Top National University",
                    program_name="Economics",
                    enrollment_year=2002,
                    accreditation_tier="A",
                    program_rank_percentile=95.0,
                    ranking_source_url="https://banpt.or.id/archive/2002",
                ),
            ),
            source_url="https://example.go.id/t1",
        )
        unacc_uni = OfficialProfile(
            official_id="T2",
            name="Unaccredited Grad",
            institution="Finance",
            role="Director",
            institution_domains=("economics", "public_finance"),
            education_fields=("economics",),
            education_level="bachelor",
            relevant_years=8.0,
            total_career_years=10.0,
            education_records=(
                EducationRecord(
                    institution_name="Unlisted College",
                    program_name="Economics",
                    enrollment_year=2002,
                    accreditation_tier="unaccredited",
                    program_rank_percentile=15.0,
                    ranking_source_url="https://banpt.or.id/archive/2002",
                ),
            ),
            source_url="https://example.go.id/t2",
        )
        res_top = evaluate_technocracy([top_uni])
        res_low = evaluate_technocracy([unacc_uni])
        self.assertGreater(res_top.score, res_low.score + 10.0)
        self.assertEqual(res_top.completeness, 1.0)
        self.assertTrue(any("unaccredited_program" in f for f in res_low.flags))

    def test_empty_network_and_background_have_zero_completeness_unless_verified(self) -> None:
        net_empty = evaluate_network_risk([], ["O1"], ["V1"])
        bg_empty = evaluate_background([], ["O1"])
        self.assertEqual(net_empty.completeness, 0.0)
        self.assertEqual(bg_empty.completeness, 0.0)

        net_clean = evaluate_network_risk([], ["O1"], ["V1"], verified_clean=True)
        bg_clean = evaluate_background([], ["O1"], verified_clean=True)
        self.assertEqual(net_clean.score, 100.0)
        self.assertEqual(bg_clean.score, 100.0)
        self.assertGreater(net_clean.completeness, 0.5)
        self.assertGreater(bg_clean.completeness, 0.5)

    def test_policy_evaluation_flags_high_spend_low_outcome(self) -> None:
        good = PolicyProgram("P1", "Good", "Inst", 100.0, 95.0, 50.0, 50.0, 10.0, True, "https://x")
        bad = PolicyProgram("P2", "Bad", "Inst", 100.0, 98.0, 50.0, 20.0, 25.0, True, "https://x")
        self.assertGreater(evaluate_policies([good]).score, 90.0)
        bad_res = evaluate_policies([bad])
        self.assertLess(bad_res.score, 45.0)
        self.assertIn("P2:high_spend_low_outcome", bad_res.flags)
        self.assertIn("P2:outcome_regression", bad_res.flags)

    def test_network_graph_shortest_path_and_betweenness(self) -> None:
        edges = [
            RelationEdge("A", "B", "DELIBERATION", 1.0, "https://x"),
            RelationEdge("B", "C", "FAMILY", 1.0, "https://x"),
            RelationEdge("C", "VND", "VENDOR_LINK", 1.0, "https://x"),
        ]
        adj = build_adjacency(edges)
        self.assertEqual(shortest_path_distance(adj, "A", "VND"), 3)
        bc = brandes_betweenness_centrality(adj)
        self.assertGreater(bc["B"], 0.0)
        self.assertEqual(bc["A"], 0.0)

        risk = evaluate_network_risk(edges, ["C"], ["VND"])
        self.assertLess(risk.score, 50.0)
        self.assertIn("C:direct_vendor_link_to_VND", risk.flags)

    def test_network_dijkstra_triangles_and_deliberation_capture(self) -> None:
        edges = [
            RelationEdge("OFF1", "VIP", "FAMILY", 1.0, "https://x"),
            RelationEdge("VIP", "VND", "VENDOR_LINK", 1.0, "https://x"),
            RelationEdge("OFF1", "VND", "DELIBERATION", 1.0, "https://x"),
            RelationEdge("OFF2", "VIP", "ALUMNI", 1.0, "https://x"),
            RelationEdge("OFF2", "NGO", "PUBLIC_CONSULTATION", 1.0, "https://x"),
        ]
        adj = build_adjacency(edges)
        d_fam = weighted_risk_distance(adj, "OFF1", "VIP")
        d_alu = weighted_risk_distance(adj, "OFF2", "VIP")
        self.assertIsNotNone(d_fam)
        self.assertIsNotNone(d_alu)
        self.assertLess(d_fam or 99.0, d_alu or 0.0)

        tris = detect_conflict_triangles(adj, {"OFF1", "OFF2"}, {"VIP", "VND"})
        self.assertEqual(len(tris), 1)

        res = evaluate_network_risk(edges, ["OFF1", "OFF2"], ["VIP", "VND"])
        self.assertTrue(any("conflict_triangle:" in f for f in res.flags))
        self.assertIn("OFF1:closed_deliberation_capture", res.flags)
        self.assertEqual(res.details["per_official"]["OFF2"]["deliberation_openness"], 1.0)

    def test_background_penalties_and_unsourced_flag(self) -> None:
        sigs = [
            BackgroundSignal("O1", "legal_conviction", 0.9, "Conviction", 2024, "https://court.go.id/1"),
            BackgroundSignal("O2", "ethics_sanction", 0.6, "Rumor", 2025, ""),
        ]
        res = evaluate_background(sigs, ["O1", "O2"])
        self.assertIn("unsourced_background_signals", res.flags)
        self.assertLess(res.details["per_official"]["O1"], res.details["per_official"]["O2"])

    def test_wealth_delta_cagr_and_excess_income(self) -> None:
        cagr = compute_cagr(100.0, 400.0, 2.0)
        self.assertAlmostEqual(cagr or 0.0, 1.0, places=5)

        recs = [
            WealthRecord("O1", 1_000.0, 6_000.0, 3.0, 1_000.0, "g1", "https://lhkpn/1"),
            WealthRecord("O2", 1_000.0, 1_500.0, 3.0, 1_000.0, "g1", "https://lhkpn/2"),
            WealthRecord("O3", 1_000.0, 1_400.0, 3.0, 1_000.0, "g1", "https://lhkpn/3"),
        ]
        res = evaluate_wealth_delta(recs)
        self.assertLess(res.details["per_official"]["O1"]["score"], 35.0)
        self.assertEqual(res.details["per_official"]["O2"]["score"], 100.0)

    def test_wealth_unexplained_inflow_composition_and_trajectory(self) -> None:
        inflow = compute_unexplained_inflow(1000.0, 3000.0, 2.0, 800.0, 0.06, 0.50)
        self.assertGreater(inflow, 1400.0)

        rec = WealthRecord(
            official_id="W1",
            wealth_before=2_000.0,
            wealth_after=8_000.0,
            years_in_office=3.0,
            estimated_official_income_total=1_500.0,
            cash_before=500.0,
            cash_after=6_400.0,
            debt_before=2_000.0,
            debt_after=0.0,
            snapshots=(
                WealthSnapshot(2023, 2_000.0, cash_equivalents=500.0, debt=2_000.0),
                WealthSnapshot(2024, 2_500.0, cash_equivalents=700.0, debt=1_500.0),
                WealthSnapshot(2025, 8_000.0, cash_equivalents=6_400.0, debt=0.0),
            ),
            source_url="https://elhkpn.kpk.go.id/w1",
        )
        res = evaluate_wealth_delta([rec])
        self.assertEqual(res.completeness, 1.0)
        self.assertTrue(any("unexplained_net_inflow" in f for f in res.flags))
        self.assertTrue(any("unexplained_cash_surge" in f for f in res.flags))
        self.assertTrue(any("high_cash_concentration" in f for f in res.flags))
        self.assertTrue(any("rapid_debt_payoff" in f for f in res.flags))
        self.assertTrue(any("single_year_wealth_jump(2025:" in f for f in res.flags))


if __name__ == "__main__":
    unittest.main()
