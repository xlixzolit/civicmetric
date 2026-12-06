"""Anti-Corruption Mathematical Optimization (Operations Research, zero external dependencies).

Implements:
1. `optimize_audit_allocation`: Exact 0/1 Knapsack dynamic programming solver (with greedy
   fallback for very large instances) to select the subset of procurement/budget projects
   that maximizes expected recoverable risk value under finite auditor-hour capacity.
2. `simulate_budget_reallocation`: Quantitative sensitivity model for reallocating routine
   overhead (e.g., personnel/goods spending) into productive capital expenditure.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

DEFAULT_FISCAL_MULTIPLIERS: dict[str, float] = {
    "belanja_pegawai": 0.65,
    "belanja_barang": 0.80,
    "belanja_modal": 1.45,
    "belanja_sosial": 1.15,
    "pendidikan": 1.50,
    "kesehatan": 1.40,
    "infrastruktur": 1.55,
    "belanja_lainnya": 0.75,
}


@dataclass(frozen=True)
class AuditCandidate:
    """Single project/contract candidate for optimal audit allocation."""

    project_id: str
    value: float
    risk_score: float  # 0.0 to 100.0
    audit_hours: int
    institution: str = ""
    category: str = ""


def optimize_audit_allocation(
    candidates: Iterable[AuditCandidate | Mapping[str, object]],
    max_hours: int,
    risk_exponent: float = 1.0,
) -> dict:
    """Select the optimal subset of projects maximizing sum((risk/100)^p * value) within max_hours.

    Uses exact 0/1 Knapsack dynamic programming when `n * max_hours <= 250_000`,
    and falls back to risk-value-per-hour greedy selection for larger capacities.
    """
    items: list[AuditCandidate] = []
    for c in candidates:
        if isinstance(c, AuditCandidate):
            item = c
        else:
            item = AuditCandidate(
                project_id=str(c.get("project_id") or c.get("tx_id") or f"P-{len(items)+1}"),
                value=float(c.get("value") or c.get("ceiling_value") or c.get("amount") or 0.0),
                risk_score=float(c.get("risk_score") or 0.0),
                audit_hours=max(1, int(round(float(c.get("audit_hours") or 4)))),
                institution=str(c.get("institution") or ""),
                category=str(c.get("category") or ""),
            )
        if item.value > 0 and item.risk_score > 0 and item.audit_hours > 0:
            items.append(item)

    cap = max(0, int(max_hours))
    if not items or cap == 0:
        return {
            "solver": "none",
            "max_hours": cap,
            "hours_used": 0,
            "hours_remaining": cap,
            "total_expected_risk_value": 0.0,
            "coverage_pct_of_total_risk": 0.0,
            "selected_projects": [],
            "skipped_count": len(items),
        }

    weights = [it.audit_hours for it in items]
    expected_vals = [
        ((max(0.0, min(100.0, it.risk_score)) / 100.0) ** risk_exponent) * it.value for it in items
    ]
    total_possible_risk = sum(expected_vals)

    n = len(items)
    selected_indices: list[int] = []

    if n * cap <= 250_000:
        solver = "exact_01_knapsack_dp"
        dp = [[0.0] * (cap + 1) for _ in range(n + 1)]
        for i in range(1, n + 1):
            w = weights[i - 1]
            v = expected_vals[i - 1]
            prev_row = dp[i - 1]
            cur_row = dp[i]
            for h in range(cap + 1):
                best = prev_row[h]
                if w <= h:
                    cand = prev_row[h - w] + v
                    if cand > best:
                        best = cand
                cur_row[h] = best

        h = cap
        for i in range(n, 0, -1):
            if dp[i][h] > dp[i - 1][h] + 1e-9:
                selected_indices.append(i - 1)
                h -= weights[i - 1]
        selected_indices.reverse()
    else:
        solver = "greedy_density_fallback"
        order = sorted(range(n), key=lambda idx: expected_vals[idx] / weights[idx], reverse=True)
        rem = cap
        for idx in order:
            if weights[idx] <= rem:
                selected_indices.append(idx)
                rem -= weights[idx]

    selected_projects = []
    hours_used = 0
    selected_risk_value = 0.0
    for idx in selected_indices:
        it = items[idx]
        ev = expected_vals[idx]
        hours_used += it.audit_hours
        selected_risk_value += ev
        selected_projects.append(
            {
                "project_id": it.project_id,
                "institution": it.institution,
                "category": it.category,
                "value": round(it.value, 2),
                "risk_score": round(it.risk_score, 1),
                "audit_hours": it.audit_hours,
                "expected_risk_value": round(ev, 2),
            }
        )

    selected_projects.sort(key=lambda p: p["expected_risk_value"], reverse=True)
    coverage = (selected_risk_value / total_possible_risk * 100.0) if total_possible_risk > 0 else 0.0

    return {
        "solver": solver,
        "max_hours": cap,
        "hours_used": hours_used,
        "hours_remaining": cap - hours_used,
        "total_expected_risk_value": round(selected_risk_value, 2),
        "coverage_pct_of_total_risk": round(coverage, 2),
        "selected_projects": selected_projects,
        "skipped_count": n - len(selected_projects),
    }


def simulate_budget_reallocation(
    budget_by_category: Mapping[str, float],
    shift_from: str = "belanja_pegawai",
    shift_to: str = "belanja_modal",
    shift_pct: float = 0.10,
    multipliers: Mapping[str, float] | None = None,
) -> dict:
    """Simulate shifting a percentage of one budget category into a higher-multiplier priority sector."""
    clean = {str(k).lower(): max(0.0, float(v)) for k, v in budget_by_category.items()}
    total = sum(clean.values())
    src = shift_from.lower()
    dst = shift_to.lower()
    pct = max(0.0, min(1.0, float(shift_pct)))

    mults = dict(DEFAULT_FISCAL_MULTIPLIERS)
    if multipliers:
        for k, v in multipliers.items():
            mults[str(k).lower()] = float(v)

    src_val = clean.get(src, 0.0)
    amount_shifted = src_val * pct

    after = dict(clean)
    after[src] = src_val - amount_shifted
    after[dst] = after.get(dst, 0.0) + amount_shifted

    def _shares(d: dict[str, float]) -> dict[str, float]:
        if total <= 0:
            return {k: 0.0 for k in d}
        return {k: round((v / total) * 100.0, 2) for k, v in d.items()}

    m_from = mults.get(src, 0.80)
    m_to = mults.get(dst, 1.30)
    before_output = sum(v * mults.get(k, 1.0) for k, v in clean.items())
    after_output = sum(v * mults.get(k, 1.0) for k, v in after.items())
    net_gain = after_output - before_output

    return {
        "total_budget": round(total, 2),
        "shift_from": src,
        "shift_to": dst,
        "shift_pct": round(pct * 100.0, 2),
        "amount_shifted": round(amount_shifted, 2),
        "before_shares_pct": _shares(clean),
        "after_shares_pct": _shares(after),
        "multiplier_from": m_from,
        "multiplier_to": m_to,
        "estimated_output_gain": round(net_gain, 2),
        "estimated_output_gain_pct": round((net_gain / before_output * 100.0) if before_output > 0 else 0.0, 2),
        "note": "Parameterized fiscal-multiplier sensitivity simulation — assumptions should be calibrated locally.",
    }
