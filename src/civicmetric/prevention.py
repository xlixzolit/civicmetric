"""Ex-Ante Corruption Prevention: Pre-Tender RUP/SIRUP Gate & Pre-Appointment Screening.

Flags structural red flags *before* public funds are disbursed or procurement officers
are appointed:
1. `screen_pretender_packages`: catches contract splitting below Perpres PBJ thresholds
   (Rp100M / Rp200M), compressed submission windows, inflated unit-price ceilings, and
   non-competitive procurement methods near legal thresholds.
2. `screen_pre_appointment`: evaluates technocratic domain fit, graph proximity to
   active agency vendors, and verified legal/ethics background records prior to appointment.

All outputs are risk-screening gates (PASS / REVIEW / HOLD) for human verification,
not legal determinations.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Iterable, Mapping

from .background import evaluate_background
from .fiscal import INDONESIA_LEGAL_THRESHOLDS, benchmark_unit_prices
from .network import build_adjacency, weighted_risk_distance
from .schemas import BackgroundSignal, FiscalTransaction, OfficialProfile, RelationEdge
from .technocracy import evaluate_technocracy


def _decision_from_risk(risk_score: float) -> str:
    if risk_score >= 60.0:
        return "HOLD"
    if risk_score >= 25.0:
        return "REVIEW"
    return "PASS"


def screen_pretender_packages(
    transactions: Iterable[FiscalTransaction],
    reference_prices: Mapping[str, float] | None = None,
    thresholds: tuple[float, ...] = INDONESIA_LEGAL_THRESHOLDS,
    short_window_days: int = 5,
    splitting_band: float = 0.15,
) -> dict:
    """Run an ex-ante risk gate on planned RUP/SIRUP procurement packages before bidding opens."""
    txs = list(transactions)
    if not txs:
        return {
            "gate_type": "pre_tender",
            "total_packages": 0,
            "hold_count": 0,
            "review_count": 0,
            "pass_count": 0,
            "total_value_at_risk": 0.0,
            "packages": [],
            "note": "Ex-ante screening gate for human verification — not legal proof.",
        }

    # Count near-threshold packages per (institution, category, threshold) to catch splitting
    near_threshold_groups: dict[tuple[str, str, float], list[str]] = defaultdict(list)
    for t in txs:
        ceiling = t.hps_estimate if (t.hps_estimate and t.hps_estimate > 0) else t.amount
        for th in thresholds:
            lower = th * (1.0 - splitting_band)
            if lower <= ceiling < th:
                near_threshold_groups[(t.institution, t.category, th)].append(t.tx_id)

    price_bench = benchmark_unit_prices(txs, reference_prices=reference_prices)
    inflated_by_tx = {a["tx_id"]: a for a in price_bench["anomalies"]}

    package_results: list[dict] = []
    counts = {"HOLD": 0, "REVIEW": 0, "PASS": 0}
    value_at_risk = 0.0

    for t in txs:
        ceiling = t.hps_estimate if (t.hps_estimate and t.hps_estimate > 0) else t.amount
        risk = 0.0
        reasons: list[str] = []

        # 1. Threshold splitting check
        for th in thresholds:
            lower = th * (1.0 - splitting_band)
            if lower <= ceiling < th:
                peers = near_threshold_groups[(t.institution, t.category, th)]
                if len(peers) >= 2:
                    risk += 45.0
                    reasons.append(
                        f"suspected_contract_splitting_below_{int(th)}(group_size={len(peers)})"
                    )
                else:
                    risk += 20.0
                    reasons.append(f"near_threshold_ceiling_below_{int(th)}")

        # 2. Compressed submission window
        if t.submission_days is not None and t.submission_days < short_window_days:
            risk += 35.0 if t.submission_days <= 2 else 25.0
            reasons.append(f"compressed_submission_window({t.submission_days}d<{short_window_days}d)")

        # 3. Inflated unit price vs reference/median
        if t.tx_id in inflated_by_tx:
            anom = inflated_by_tx[t.tx_id]
            risk += 40.0 if anom["markup_pct"] >= 60.0 else 30.0
            reasons.append(f"inflated_unit_price(+{anom['markup_pct']:.1f}%_vs_ref)")

        # 4. Direct procurement near threshold
        if (
            t.procurement_method
            and "langsung" in t.procurement_method.lower()
            and any((th * 0.85) <= ceiling < th for th in thresholds)
        ):
            risk += 20.0
            reasons.append("direct_procurement_near_legal_cap")

        risk = min(100.0, risk)
        decision = _decision_from_risk(risk)
        counts[decision] += 1
        if decision in {"HOLD", "REVIEW"}:
            value_at_risk += ceiling

        package_results.append(
            {
                "tx_id": t.tx_id,
                "institution": t.institution,
                "category": t.category,
                "ceiling_value": round(ceiling, 2),
                "risk_score": round(risk, 1),
                "decision": decision,
                "reasons": reasons,
                "source_url": t.source_url,
            }
        )

    package_results.sort(key=lambda p: (p["risk_score"], p["ceiling_value"]), reverse=True)
    return {
        "gate_type": "pre_tender",
        "total_packages": len(txs),
        "hold_count": counts["HOLD"],
        "review_count": counts["REVIEW"],
        "pass_count": counts["PASS"],
        "total_value_at_risk": round(value_at_risk, 2),
        "packages": package_results,
        "note": "Ex-ante screening gate for human verification — not legal proof.",
    }


def screen_pre_appointment(
    candidate: OfficialProfile,
    relations: Iterable[RelationEdge] = (),
    active_vendors: Iterable[str] = (),
    background_signals: Iterable[BackgroundSignal] = (),
) -> dict:
    """Run an ex-ante conflict-of-interest & technocracy fit check before appointing an official."""
    tech_mod = evaluate_technocracy([candidate])
    bg_list = [s for s in background_signals if s.official_id == candidate.official_id]
    bg_mod = evaluate_background(bg_list, [candidate.official_id])

    vendors = [v for v in active_vendors if v]
    adj = build_adjacency(relations)

    closest_vendor: str | None = None
    min_dist: float | None = None
    if vendors and candidate.official_id in adj:
        for v in vendors:
            d = weighted_risk_distance(adj, candidate.official_id, v)
            if d is not None and (min_dist is None or d < min_dist):
                min_dist = d
                closest_vendor = v

    risk = 0.0
    reasons: list[str] = []

    # 1. Conflict-of-interest proximity to active vendors
    if min_dist is not None:
        if min_dist <= 1.5:
            risk += 65.0
            reasons.append(f"direct_vendor_conflict_link(vendor={closest_vendor},dist={min_dist:.2f})")
        elif min_dist <= 2.5:
            risk += 35.0
            reasons.append(f"indirect_vendor_conflict_link(vendor={closest_vendor},dist={min_dist:.2f})")

    # 2. Verified background red flags
    severe_bg = [s for s in bg_list if s.severity >= 0.7]
    if severe_bg:
        risk += 60.0
        reasons.append(f"verified_background_alert({severe_bg[0].category})")
    elif bg_list and bg_mod.score < 80.0:
        risk += 25.0
        reasons.append(f"background_review_needed(score={bg_mod.score:.1f})")

    # 3. Technocracy domain mismatch
    if tech_mod.score < 45.0:
        risk += 30.0
        reasons.append(f"low_technocracy_domain_fit(score={tech_mod.score:.1f})")
    elif tech_mod.score < 60.0:
        risk += 15.0
        reasons.append(f"moderate_technocracy_fit(score={tech_mod.score:.1f})")

    risk = min(100.0, risk)
    decision = _decision_from_risk(risk)

    return {
        "gate_type": "pre_appointment",
        "official_id": candidate.official_id,
        "name": candidate.name,
        "institution": candidate.institution,
        "role": candidate.role,
        "decision": decision,
        "risk_score": round(risk, 1),
        "technocracy_score": tech_mod.score,
        "background_score": bg_mod.score if bg_list else None,
        "closest_vendor": closest_vendor,
        "vendor_risk_distance": round(min_dist, 3) if min_dist is not None else None,
        "reasons": reasons,
        "note": "Ex-ante screening gate for human verification — not legal proof.",
    }
