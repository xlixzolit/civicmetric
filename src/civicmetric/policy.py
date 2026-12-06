"""Module 2: Policy & Program Outcome — Goodhart's Law Guard & Difference-in-Differences (DiD)."""

from __future__ import annotations

import random
from statistics import mean, stdev
from typing import Iterable, Mapping

from .schemas import ModuleScore, PolicyProgram, collect_sources


def difference_in_differences(
    treat_pre: float,
    treat_post: float,
    control_pre: float,
    control_post: float,
    higher_is_better: bool = True,
) -> float:
    """Compute canonical Difference-in-Differences (DiD) causal policy impact estimate.

    DiD = (treat_post - treat_pre) - (control_post - control_pre).
    If `higher_is_better=False` (e.g. poverty or stunting rate), the sign is inverted
    so positive DiD always means net beneficial impact.
    """
    raw = (treat_post - treat_pre) - (control_post - control_pre)
    return round(raw if higher_is_better else -raw, 4)


def panel_difference_in_differences(
    treat_series: Mapping[int, float],
    control_series: Mapping[int, float],
    treatment_year: int,
    higher_is_better: bool = True,
    parallel_trend_tolerance: float = 0.25,
    bootstrap_samples: int = 500,
    confidence_level: float = 0.95,
    bootstrap_seed: int = 42,
) -> dict:
    """Multi-period Panel Difference-in-Differences with parallel-trends diagnostic and Bootstrap CI.

    Checks whether treated and control regions moved along comparable trajectories before
    `treatment_year`, and estimates a non-parametric bootstrap confidence interval across
    pre/post period gaps when multiple periods are available.
    """
    shared_years = sorted(set(treat_series.keys()) & set(control_series.keys()))
    pre_years = [y for y in shared_years if y < treatment_year]
    post_years = [y for y in shared_years if y >= treatment_year]

    if not pre_years or not post_years:
        return {
            "did_estimate": None,
            "pre_years": pre_years,
            "post_years": post_years,
            "parallel_trends_ok": None,
            "max_pre_divergence": None,
            "bootstrap_ci": None,
            "flags": ("insufficient_panel_years",),
        }

    treat_pre_mean = mean(treat_series[y] for y in pre_years)
    treat_post_mean = mean(treat_series[y] for y in post_years)
    ctrl_pre_mean = mean(control_series[y] for y in pre_years)
    ctrl_post_mean = mean(control_series[y] for y in post_years)

    did = difference_in_differences(
        treat_pre_mean,
        treat_post_mean,
        ctrl_pre_mean,
        ctrl_post_mean,
        higher_is_better=higher_is_better,
    )

    flags: list[str] = []
    parallel_ok: bool | None = None
    max_div: float | None = None

    if len(pre_years) >= 2:
        pre_diffs = [
            (treat_series[y2] - treat_series[y1]) - (control_series[y2] - control_series[y1])
            for y1, y2 in zip(pre_years, pre_years[1:])
        ]
        max_div = round(max(abs(d) for d in pre_diffs), 4)
        scale = max(abs(treat_pre_mean) * parallel_trend_tolerance, 0.5)
        parallel_ok = max_div <= scale
        if not parallel_ok:
            flags.append(f"parallel_trends_violation(max_pre_diff={max_div:.3f})")
    else:
        flags.append("single_pre_period_cannot_verify_parallel_trends")

    # Non-parametric bootstrap confidence interval over period-level treatment-control gaps
    bootstrap_ci: dict | None = None
    if bootstrap_samples >= 20 and (len(pre_years) >= 2 or len(post_years) >= 2):
        sign = 1.0 if higher_is_better else -1.0
        pre_gaps = [treat_series[y] - control_series[y] for y in pre_years]
        post_gaps = [treat_series[y] - control_series[y] for y in post_years]
        rng = random.Random(bootstrap_seed)
        n_pre = len(pre_gaps)
        n_post = len(post_gaps)
        draws: list[float] = []
        for _ in range(bootstrap_samples):
            pre_m = sum(pre_gaps[rng.randrange(n_pre)] for _ in range(n_pre)) / n_pre
            post_m = sum(post_gaps[rng.randrange(n_post)] for _ in range(n_post)) / n_post
            draws.append(sign * (post_m - pre_m))
        draws.sort()
        alpha = max(0.001, min(0.5, (1.0 - confidence_level) / 2.0))
        lo_idx = max(0, min(len(draws) - 1, int(alpha * len(draws))))
        hi_idx = max(0, min(len(draws) - 1, int((1.0 - alpha) * len(draws)) - 1))
        ci_low = round(draws[lo_idx], 4)
        ci_high = round(draws[hi_idx], 4)
        se = round(stdev(draws), 4) if len(draws) >= 2 else 0.0
        significant = (ci_low > 0.0) or (ci_high < 0.0)
        bootstrap_ci = {
            "level": confidence_level,
            "samples": bootstrap_samples,
            "ci_low": ci_low,
            "ci_high": ci_high,
            "se": se,
            "statistically_significant": significant,
        }
        if not significant:
            flags.append(f"did_ci_includes_zero({ci_low:+.3f}..{ci_high:+.3f})")

    if did < 0:
        flags.append(f"negative_panel_did({did:+.3f})")

    return {
        "did_estimate": did,
        "treat_pre_mean": round(treat_pre_mean, 4),
        "treat_post_mean": round(treat_post_mean, 4),
        "control_pre_mean": round(ctrl_pre_mean, 4),
        "control_post_mean": round(ctrl_post_mean, 4),
        "pre_years": pre_years,
        "post_years": post_years,
        "parallel_trends_ok": parallel_ok,
        "max_pre_divergence": max_div,
        "bootstrap_ci": bootstrap_ci,
        "flags": tuple(flags),
    }


def score_policy_program(program: PolicyProgram) -> tuple[float, float, list[str], dict]:
    """Score a single policy/program (0..100) with Goodhart's Law guard & optional DiD.

    - `independent_outcome` metrics receive full weight (1.0) and uncapped scoring.
    - `administrative_output` metrics (e.g. raw budget absorption, IKPA, meeting counts)
      are capped at 80.0 and flagged to guard against Goodhart's Law.
    - When `baseline_metric`, `control_baseline_metric`, and `control_actual_metric` are
      provided, DiD is computed and factored into the causal progress component.
    """
    flags: list[str] = []
    has_did = (
        program.baseline_metric is not None
        and program.control_baseline_metric is not None
        and program.control_actual_metric is not None
    )
    filled = sum(
        [
            program.budget_allocated > 0,
            program.budget_realized >= 0,
            program.target_metric != 0,
            program.baseline_metric is not None,
            has_did,
            bool(program.source_url),
        ]
    )
    completeness = filled / 6.0

    # Target attainment
    if program.target_metric == 0:
        attainment = 0.0
        flags.append(f"{program.program_id}:zero_target_metric")
    elif program.higher_is_better:
        attainment = max(0.0, min(1.2, program.actual_metric / program.target_metric))
    else:
        if program.actual_metric <= 0:
            attainment = 1.2
        else:
            attainment = max(0.0, min(1.2, program.target_metric / program.actual_metric))
    attainment_norm = min(1.0, attainment)

    if attainment < 0.70:
        flags.append(f"{program.program_id}:below_target_expectation")

    # Budget execution
    if program.budget_allocated > 0:
        absorption = program.budget_realized / program.budget_allocated
    else:
        absorption = 0.0
        flags.append(f"{program.program_id}:missing_budget_allocation")

    if absorption > 1.10:
        flags.append(f"{program.program_id}:budget_overrun")
        budget_eff = max(0.0, 1.0 - (absorption - 1.0))
    elif absorption < 0.50:
        flags.append(f"{program.program_id}:low_budget_absorption")
        budget_eff = absorption / 0.50 * 0.70
    else:
        if absorption > 0.85 and attainment < 0.60:
            flags.append(f"{program.program_id}:high_spend_low_outcome")
            budget_eff = 0.35
        else:
            budget_eff = min(1.0, attainment_norm / max(0.5, absorption))

    # Causal DiD or baseline improvement
    did_estimate: float | None = None
    if has_did:
        did_estimate = difference_in_differences(
            program.baseline_metric,  # type: ignore[arg-type]
            program.actual_metric,
            program.control_baseline_metric,  # type: ignore[arg-type]
            program.control_actual_metric,  # type: ignore[arg-type]
            higher_is_better=program.higher_is_better,
        )
        planned_gain = abs(program.target_metric - program.baseline_metric) or 1.0  # type: ignore[operator]
        causal_score = max(0.0, min(1.0, 0.50 + 0.50 * (did_estimate / planned_gain)))
        if did_estimate < 0:
            flags.append(f"{program.program_id}:negative_did_causal_effect({did_estimate:+.2f})")
    elif program.baseline_metric is not None and program.baseline_metric != program.target_metric:
        planned_delta = program.target_metric - program.baseline_metric
        actual_delta = program.actual_metric - program.baseline_metric
        progress = actual_delta / planned_delta
        causal_score = max(0.0, min(1.0, progress))
        if progress < 0:
            flags.append(f"{program.program_id}:outcome_regression")
    else:
        causal_score = attainment_norm

    raw_score = 100.0 * (0.55 * attainment_norm + 0.20 * budget_eff + 0.25 * causal_score)

    is_admin = program.metric_type.strip().lower() == "administrative_output"
    if is_admin:
        # Goodhart's Law guard: administrative outputs alone cannot claim >80 outcome excellence
        score = min(80.0, raw_score)
        flags.append(f"{program.program_id}:administrative_metric_only_goodhart_guard")
    else:
        score = raw_score

    detail = {
        "name": program.name,
        "metric_type": program.metric_type,
        "attainment_ratio": round(attainment, 3),
        "budget_absorption": round(absorption, 3),
        "did_estimate": did_estimate,
        "score": round(score, 2),
        "flags": flags,
    }
    return round(score, 2), round(completeness, 3), flags, detail


def evaluate_policies(programs: Iterable[PolicyProgram]) -> ModuleScore:
    """Evaluate aggregate policy/program efficacy, weighting independent outcomes over admin outputs."""
    items = list(programs)
    if not items:
        return ModuleScore(
            module="policy",
            score=50.0,
            completeness=0.0,
            flags=("no_policy_programs",),
            details={"count": 0, "per_program": {}},
            sources=(),
        )

    per_program: dict[str, dict] = {}
    weighted_sum = 0.0
    weight_total = 0.0
    comps: list[float] = []
    all_flags: list[str] = []

    for p in items:
        sc, comp, fl, det = score_policy_program(p)
        w = 0.5 if p.metric_type.strip().lower() == "administrative_output" else 1.0
        weighted_sum += sc * w
        weight_total += w
        comps.append(comp)
        all_flags.extend(fl)
        per_program[p.program_id] = det

    return ModuleScore(
        module="policy",
        score=round(weighted_sum / max(1e-9, weight_total), 2),
        completeness=round(sum(comps) / len(comps), 3),
        flags=tuple(all_flags),
        details={"count": len(items), "per_program": per_program},
        sources=collect_sources(items),
    )
