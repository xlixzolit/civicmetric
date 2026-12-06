"""Module 5: Wealth Delta (LHKPN Anomaly) — unexplained inflow, asset composition, and trajectory."""

from __future__ import annotations

import math
from statistics import mean, stdev
from typing import Iterable

from .schemas import ModuleScore, WealthRecord, collect_sources


def compute_cagr(before: float, after: float, years: float) -> float | None:
    """Compute Compound Annual Growth Rate for positive wealth transitions."""
    if before <= 0 or after <= 0 or years <= 0:
        return None
    return (after / before) ** (1.0 / years) - 1.0


def compute_unexplained_inflow(
    wealth_before: float,
    wealth_after: float,
    years: float,
    official_income_total: float,
    expected_asset_return: float = 0.06,
    savings_rate: float = 0.50,
) -> float:
    """Estimate unexplained net wealth inflow after adjusting for asset appreciation & official savings.

    Formula:
        unexplained = W_after - W_before * (1 + r)^t - (official_income_total * savings_rate)
    """
    t = max(0.0, years)
    expected_from_assets = max(0.0, wealth_before) * ((1.0 + expected_asset_return) ** t)
    expected_from_income = max(0.0, official_income_total) * max(0.0, min(1.0, savings_rate))
    return wealth_after - expected_from_assets - expected_from_income


def _extract_cash_and_debt(r: WealthRecord) -> tuple[float | None, float | None, float | None, float | None]:
    cash_b, cash_a = r.cash_before, r.cash_after
    debt_b, debt_a = r.debt_before, r.debt_after
    if r.snapshots:
        ordered = sorted(r.snapshots, key=lambda s: s.year)
        if cash_b is None:
            cash_b = ordered[0].cash_equivalents
        if cash_a is None:
            cash_a = ordered[-1].cash_equivalents
        if debt_b is None:
            debt_b = ordered[0].debt
        if debt_a is None:
            debt_a = ordered[-1].debt
    return cash_b, cash_a, debt_b, debt_a


def evaluate_wealth_delta(
    records: Iterable[WealthRecord],
    excess_ratio_threshold: float = 1.5,
    cagr_threshold: float = 0.25,
    expected_asset_return: float = 0.06,
    business_asset_return: float = 0.15,
    savings_rate: float = 0.50,
) -> ModuleScore:
    """Evaluate pre- vs post-tenure wealth disclosures (e.g. LHKPN).

    Checks:
    1. Unexplained net inflow after expected asset return & savings rate.
    2. Raw delta vs estimated official income & CAGR.
    3. Asset composition anomalies: sudden cash surge, high cash concentration, rapid debt payoff.
    4. Multi-year trajectory: sharp single-year wealth jump across annual snapshots.
    5. Peer-group Z-score (when >= 3 records in peer group).
    """
    items = list(records)
    if not items:
        return ModuleScore(
            module="wealth",
            score=50.0,
            completeness=0.0,
            flags=("no_wealth_records",),
            details={"count": 0, "per_official": {}},
            sources=(),
        )

    peer_deltas: dict[str, list[float]] = {}
    for r in items:
        peer_deltas.setdefault(r.peer_group, []).append(r.wealth_after - r.wealth_before)

    per_official: dict[str, dict] = {}
    scores: list[float] = []
    comps: list[float] = []
    flags: list[str] = []

    for r in items:
        cash_b, cash_a, debt_b, debt_a = _extract_cash_and_debt(r)
        has_composition = (cash_b is not None and cash_a is not None) or (
            debt_b is not None and debt_a is not None
        )
        has_trajectory = len(r.snapshots) >= 2

        filled = sum(
            [
                r.wealth_before >= 0,
                r.wealth_after >= 0,
                r.years_in_office > 0,
                r.estimated_official_income_total > 0,
                bool(r.source_url),
                has_composition,
                has_trajectory,
            ]
        )
        # Base 5 fields yield up to 0.80 completeness; composition + trajectory reach 1.00
        base_comp = sum(
            [
                r.wealth_before >= 0,
                r.wealth_after >= 0,
                r.years_in_office > 0,
                r.estimated_official_income_total > 0,
                bool(r.source_url),
            ]
        ) / 5.0
        bonus_comp = 0.10 * int(has_composition) + 0.10 * int(has_trajectory)
        comps.append(min(1.0, 0.80 * base_comp + bonus_comp))

        delta = r.wealth_after - r.wealth_before
        cagr = compute_cagr(r.wealth_before, r.wealth_after, r.years_in_office)

        # Blend expected asset return when declared securities/business holdings are reported
        sec_val = r.securities_value
        if sec_val is None and r.snapshots:
            ordered_snaps = sorted(r.snapshots, key=lambda s: s.year)
            sec_val = ordered_snaps[-1].securities_value
        if sec_val is not None and sec_val > 0 and max(r.wealth_before, r.wealth_after) > 0:
            sec_share = min(1.0, sec_val / max(r.wealth_before, r.wealth_after))
            effective_return = (
                sec_share * business_asset_return + (1.0 - sec_share) * expected_asset_return
            )
        else:
            effective_return = expected_asset_return

        unexplained = compute_unexplained_inflow(
            r.wealth_before,
            r.wealth_after,
            r.years_in_office,
            r.estimated_official_income_total,
            expected_asset_return=effective_return,
            savings_rate=savings_rate,
        )

        expected_asset_growth = max(
            0.0,
            max(0.0, r.wealth_before) * (((1.0 + effective_return) ** max(0.0, r.years_in_office)) - 1.0),
        )
        benchmark_capacity = max(0.0, r.estimated_official_income_total) + expected_asset_growth

        if r.estimated_official_income_total > 0:
            income_ratio = delta / r.estimated_official_income_total
            unexplained_ratio = unexplained / r.estimated_official_income_total
        else:
            income_ratio = None
            unexplained_ratio = None

        unexplained_capacity_ratio = (
            unexplained / benchmark_capacity if benchmark_capacity > 0 else unexplained_ratio
        )

        group_vals = peer_deltas.get(r.peer_group, [])
        if len(group_vals) >= 3:
            sd = stdev(group_vals)
            peer_z = (delta - mean(group_vals)) / sd if sd > 0 else 0.0
        else:
            peer_z = None

        penalty = 0.0
        local_flags: list[str] = []

        # 1. Unexplained net inflow (scaled against total expected income + asset-return capacity)
        if (
            unexplained_capacity_ratio is not None
            and unexplained_capacity_ratio > 1.0
            and (unexplained_ratio is None or unexplained_ratio > 1.0)
        ):
            penalty += min(45.0, 18.0 + (unexplained_capacity_ratio - 1.0) * 14.0)
            local_flags.append(
                f"{r.official_id}:unexplained_net_inflow({unexplained_capacity_ratio:.2f}x_capacity)"
            )
        elif (
            income_ratio is not None
            and income_ratio > excess_ratio_threshold
            and (benchmark_capacity <= 0 or delta / benchmark_capacity > excess_ratio_threshold)
        ):
            cap_ratio = delta / benchmark_capacity if benchmark_capacity > 0 else income_ratio
            excess = cap_ratio - excess_ratio_threshold
            penalty += min(35.0, 15.0 + excess * 12.0)
            local_flags.append(f"{r.official_id}:wealth_exceeds_official_income({cap_ratio:.2f}x)")

        # 2. High CAGR
        if cagr is not None and cagr > cagr_threshold:
            penalty += min(25.0, (cagr - cagr_threshold) * 80.0)
            local_flags.append(f"{r.official_id}:high_wealth_cagr({cagr * 100:.1f}%/yr)")

        # 3. Asset composition anomalies (cash & debt)
        cash_delta: float | None = None
        cash_share: float | None = None
        if cash_b is not None and cash_a is not None:
            cash_delta = cash_a - cash_b
            if r.estimated_official_income_total > 0 and cash_delta > r.estimated_official_income_total * 1.2:
                penalty += 15.0
                local_flags.append(
                    f"{r.official_id}:unexplained_cash_surge({cash_delta / r.estimated_official_income_total:.2f}x_income)"
                )
        if cash_a is not None and r.wealth_after > 0:
            cash_share = cash_a / r.wealth_after
            if cash_share >= 0.75:
                penalty += 8.0
                local_flags.append(f"{r.official_id}:high_cash_concentration({cash_share * 100:.0f}%)")

        debt_reduction: float | None = None
        if debt_b is not None and debt_a is not None:
            debt_reduction = debt_b - debt_a
            if r.estimated_official_income_total > 0 and debt_reduction > r.estimated_official_income_total:
                penalty += 15.0
                local_flags.append(
                    f"{r.official_id}:rapid_debt_payoff({debt_reduction / r.estimated_official_income_total:.2f}x_income)"
                )

        # 4. Multi-year trajectory single-year jump
        max_yoy_jump: dict | None = None
        if len(r.snapshots) >= 2:
            ordered = sorted(r.snapshots, key=lambda s: s.year)
            annual_income = (
                r.estimated_official_income_total / max(1.0, r.years_in_office)
                if r.estimated_official_income_total > 0
                else 0.0
            )
            best_pct = -1.0
            for prev, curr in zip(ordered, ordered[1:]):
                if prev.total_wealth > 0 and curr.total_wealth > 0:
                    year_gap = max(1, curr.year - prev.year)
                    yoy_delta = curr.total_wealth - prev.total_wealth
                    annualized_pct = (curr.total_wealth / prev.total_wealth) ** (1.0 / year_gap) - 1.0
                    if annualized_pct > best_pct:
                        best_pct = annualized_pct
                        max_yoy_jump = {
                            "from_year": prev.year,
                            "to_year": curr.year,
                            "year_gap": year_gap,
                            "annualized_pct": round(annualized_pct * 100.0, 2),
                            "yoy_delta": round(yoy_delta, 2),
                        }
                    if annualized_pct > 0.50 and (annual_income == 0.0 or (yoy_delta / year_gap) > 0.75 * annual_income):
                        penalty += 15.0
                        if year_gap == 1:
                            local_flags.append(
                                f"{r.official_id}:single_year_wealth_jump({curr.year}:+{annualized_pct * 100:.1f}%)"
                            )
                        else:
                            local_flags.append(
                                f"{r.official_id}:rapid_multi_year_jump({prev.year}-{curr.year}:+{annualized_pct * 100:.1f}%/yr)"
                            )

        # 5. Peer-group Z-score
        if peer_z is not None and peer_z > 2.0:
            penalty += min(20.0, (peer_z - 2.0) * 10.0)
            local_flags.append(f"{r.official_id}:peer_wealth_outlier(z={peer_z:.2f})")

        score = max(0.0, min(100.0, 100.0 - penalty))
        scores.append(score)
        flags.extend(local_flags)

        per_official[r.official_id] = {
            "wealth_before": r.wealth_before,
            "wealth_after": r.wealth_after,
            "delta": round(delta, 2),
            "unexplained_inflow": round(unexplained, 2),
            "cagr": round(cagr, 4) if cagr is not None and not math.isnan(cagr) else None,
            "delta_to_income_ratio": round(income_ratio, 3) if income_ratio is not None else None,
            "cash_delta": round(cash_delta, 2) if cash_delta is not None else None,
            "cash_share": round(cash_share, 3) if cash_share is not None else None,
            "debt_reduction": round(debt_reduction, 2) if debt_reduction is not None else None,
            "max_yoy_jump": max_yoy_jump,
            "peer_z_score": round(peer_z, 3) if peer_z is not None else None,
            "score": round(score, 2),
            "flags": local_flags,
        }

    return ModuleScore(
        module="wealth",
        score=round(sum(scores) / len(scores), 2),
        completeness=round(sum(comps) / len(comps), 3),
        flags=tuple(flags),
        details={"count": len(items), "per_official": per_official},
        sources=collect_sources(items),
    )
