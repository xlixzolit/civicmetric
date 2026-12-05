"""Composite Governance Index: Non-Compensatory Geometric Mean, Hard Veto Cap & Sensitivity."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
import random
from statistics import mean, stdev
from typing import Mapping, Sequence

from .schemas import ModuleScore

DEFAULT_WEIGHTS: dict[str, float] = {
    "technocracy": 0.18,
    "policy": 0.22,
    "network": 0.15,
    "background": 0.12,
    "wealth": 0.13,
    "fiscal": 0.20,
}

_TIER_ORDER = ("high_risk", "elevated_risk", "moderate_risk", "low_risk")


@dataclass(frozen=True)
class CompositeAuditResult:
    """Aggregated multi-module governance & fiscal integrity assessment."""

    entity_name: str
    composite_score: float  # 0..100 (primary aggregation)
    confidence_score: float  # 0..100 (weighted data completeness)
    risk_tier: str  # low_risk | moderate_risk | elevated_risk | high_risk
    module_scores: dict[str, ModuleScore]
    weights_used: dict[str, float]
    aggregation_method: str = "geometric"
    linear_score: float = 50.0
    geometric_score: float = 50.0
    veto_reasons: tuple[str, ...] = ()
    sensitivity: dict = field(default_factory=dict)
    all_flags: tuple[str, ...] = ()
    all_sources: tuple[str, ...] = ()


def _classify_risk(score: float) -> str:
    if score >= 80.0:
        return "low_risk"
    if score >= 60.0:
        return "moderate_risk"
    if score >= 40.0:
        return "elevated_risk"
    return "high_risk"


def _weighted_linear(
    scores_by_mod: Mapping[str, float],
    weights: Mapping[str, float],
) -> float:
    total_w = sum(weights[m] for m in scores_by_mod if m in weights and weights[m] > 0)
    if total_w <= 0:
        return 50.0
    return sum(scores_by_mod[m] * weights[m] for m in scores_by_mod if m in weights) / total_w


def _weighted_geometric(
    scores_by_mod: Mapping[str, float],
    weights: Mapping[str, float],
    floor: float = 1.0,
) -> float:
    """Non-compensatory weighted geometric mean: exp(sum(w_i * ln(max(floor, x_i))) / sum(w_i))."""
    total_w = sum(weights[m] for m in scores_by_mod if m in weights and weights[m] > 0)
    if total_w <= 0:
        return 50.0
    log_sum = sum(
        weights[m] * math.log(max(floor, scores_by_mod[m]))
        for m in scores_by_mod
        if m in weights and weights[m] > 0
    )
    return math.exp(log_sum / total_w)


def _check_hard_veto(
    mod_map: Mapping[str, ModuleScore],
    all_flags: Sequence[str],
) -> tuple[str | None, tuple[str, ...]]:
    """Apply non-compensatory Hard Veto caps when critical verified risk signals exist."""
    reasons: list[str] = []
    cap_tier: str | None = None

    for fl in all_flags:
        low = fl.lower()
        if "legal_conviction" in low or "procurement_blacklist" in low:
            reasons.append(f"critical_flag:{fl}")
            cap_tier = "elevated_risk"

    for name, ms in mod_map.items():
        if ms.completeness > 0 and ms.score < 25.0:
            reasons.append(f"critical_module_failure:{name}({ms.score:.1f})")
            cap_tier = "elevated_risk"

    has_bunching = any("threshold_bunching" in f for f in all_flags)
    has_monopoly = any("high_vendor_concentration" in f for f in all_flags)
    if has_bunching and has_monopoly:
        reasons.append("compound_procurement_capture:bunching+monopoly")
        cap_tier = "elevated_risk"

    return cap_tier, tuple(reasons)


def _apply_tier_cap(tier: str, cap: str | None) -> str:
    if cap is None:
        return tier
    return cap if _TIER_ORDER.index(tier) > _TIER_ORDER.index(cap) else tier


def weight_sensitivity_analysis(
    module_scores: Mapping[str, ModuleScore],
    base_weights: Mapping[str, float],
    aggregation: str = "geometric",
    perturbation: float = 0.25,
    trials: int = 200,
    seed: int = 42,
) -> dict:
    """Perturb module weights by +/- perturbation to verify stability of the composite score."""
    active_mods = [m for m, ms in module_scores.items() if ms.completeness > 0 and m in base_weights]
    if not active_mods:
        return {"trials": 0, "min": 50.0, "max": 50.0, "mean": 50.0, "stdev": 0.0, "stable_tier": True}

    scores_map = {m: module_scores[m].score for m in active_mods}
    agg_fn = _weighted_linear if aggregation == "linear" else _weighted_geometric
    rng = random.Random(seed)
    samples: list[float] = []
    tiers: set[str] = set()

    for _ in range(trials):
        perturbed = {
            m: max(0.01, base_weights[m] * rng.uniform(1.0 - perturbation, 1.0 + perturbation))
            for m in active_mods
        }
        val = agg_fn(scores_map, perturbed)
        samples.append(val)
        tiers.add(_classify_risk(val))

    return {
        "trials": trials,
        "perturbation_pct": int(perturbation * 100),
        "min": round(min(samples), 2),
        "max": round(max(samples), 2),
        "mean": round(mean(samples), 2),
        "stdev": round(stdev(samples), 2) if len(samples) > 1 else 0.0,
        "stable_tier": len(tiers) == 1,
        "tiers_observed": sorted(tiers),
    }


def compute_composite_index(
    entity_name: str,
    modules: Sequence[ModuleScore],
    weights: Mapping[str, float] | None = None,
    aggregation: str = "geometric",
    sensitivity_trials: int = 200,
) -> CompositeAuditResult:
    """Combine module scores using non-compensatory geometric mean (or linear) + Hard Veto cap."""
    w = dict(DEFAULT_WEIGHTS)
    if weights:
        w.update(weights)

    mod_map = {m.module: m for m in modules}
    available_scores = {m: ms.score for m, ms in mod_map.items() if ms.completeness > 0 and m in w}

    lin_score = _weighted_linear(available_scores, w)
    geo_score = _weighted_geometric(available_scores, w)
    composite = lin_score if aggregation == "linear" else geo_score

    total_w = sum(w.get(m, 0.0) for m in mod_map) or 1.0
    confidence = 100.0 * sum(ms.completeness * w.get(m, 0.0) for m, ms in mod_map.items()) / total_w

    all_flags: list[str] = []
    all_sources: list[str] = []
    for ms in modules:
        all_flags.extend(ms.flags)
        for src in ms.sources:
            if src not in all_sources:
                all_sources.append(src)

    cap_tier, veto_reasons = _check_hard_veto(mod_map, all_flags)
    risk_tier = _apply_tier_cap(_classify_risk(composite), cap_tier)

    sensitivity = weight_sensitivity_analysis(
        mod_map, w, aggregation=aggregation, trials=sensitivity_trials
    )

    return CompositeAuditResult(
        entity_name=entity_name,
        composite_score=round(composite, 2),
        confidence_score=round(confidence, 2),
        risk_tier=risk_tier,
        module_scores=mod_map,
        weights_used={m: w[m] for m in mod_map if m in w},
        aggregation_method=aggregation,
        linear_score=round(lin_score, 2),
        geometric_score=round(geo_score, 2),
        veto_reasons=veto_reasons,
        sensitivity=sensitivity,
        all_flags=tuple(all_flags),
        all_sources=tuple(all_sources),
    )
