"""Module 1: Technocracy Fit — domain alignment, career depth, and time-aligned program quality."""

from __future__ import annotations

from typing import Iterable

from .schemas import EducationRecord, ModuleScore, OfficialProfile, collect_sources

_LEVEL_WEIGHTS: dict[str, float] = {
    "high_school": 0.40,
    "diploma": 0.65,
    "bachelor": 0.80,
    "master": 0.92,
    "doctorate": 1.00,
}

_ACCREDITATION_SCORES: dict[str, float] = {
    "a": 1.00,
    "unggul": 1.00,
    "b": 0.75,
    "baik_sekali": 0.75,
    "baik sekali": 0.75,
    "c": 0.50,
    "baik": 0.50,
    "unaccredited": 0.25,
    "tidak_terakreditasi": 0.25,
}


def _normalize_tokens(items: Iterable[str]) -> set[str]:
    return {item.strip().lower() for item in items if item and item.strip()}


def score_education_quality(records: Iterable[EducationRecord]) -> tuple[float | None, float, list[str]]:
    """Score time-aligned institutional/program quality at enrollment year (0..1).

    Returns (quality_score_or_None, metadata_completeness, flags).
    Uses `program_rank_percentile` (0..100) and/or `accreditation_tier` at `enrollment_year`.
    """
    recs = list(records)
    if not recs:
        return None, 0.0, []

    scores: list[float] = []
    meta_parts: list[float] = []
    flags: list[str] = []

    for r in recs:
        components: list[float] = []
        if r.program_rank_percentile is not None:
            pct = max(0.0, min(100.0, float(r.program_rank_percentile)))
            components.append(pct / 100.0)
        if r.accreditation_tier:
            acc = _ACCREDITATION_SCORES.get(r.accreditation_tier.strip().lower())
            if acc is not None:
                components.append(acc)
                if acc <= 0.25:
                    flags.append(f"unaccredited_program:{r.institution_name}")

        has_time_anchor = r.enrollment_year is not None
        has_quality = bool(components)
        has_source = bool(r.ranking_source_url)
        meta_parts.append((int(has_time_anchor) + int(has_quality) + int(has_source)) / 3.0)

        if has_quality:
            scores.append(sum(components) / len(components))
        else:
            flags.append(f"missing_program_ranking:{r.institution_name}")

    quality = (sum(scores) / len(scores)) if scores else None
    meta_comp = sum(meta_parts) / len(meta_parts)
    return quality, meta_comp, flags


def score_official_technocracy(
    profile: OfficialProfile,
    program_quality_weight: float = 0.15,
) -> tuple[float, float, list[str]]:
    """Compute a single official's technocracy fit score (0..100) and completeness (0..1).

    Base components:
    - Domain alignment (45%): overlap between education fields and institution mandate domains.
    - Relevant experience depth & ratio (30%): min(relevant_years/10, 1)*0.6 + (relevant/total)*0.4.
    - Academic level (10%): degree weight scaled by domain alignment.
    - Time-aligned program quality (default 15%): accreditation/ranking at enrollment year when provided;
      if unavailable, weights re-normalize cleanly over the other 3 components and completeness reflects the gap.
    """
    flags: list[str] = []
    inst_domains = _normalize_tokens(profile.institution_domains)
    edu_fields = _normalize_tokens(profile.education_fields)
    prog_quality, prog_comp, prog_flags = score_education_quality(profile.education_records)
    flags.extend(f"{profile.official_id}:{f}" for f in prog_flags)

    base_filled = sum(
        [
            bool(inst_domains),
            bool(edu_fields),
            profile.total_career_years > 0,
            bool(profile.education_level),
            bool(profile.source_url),
        ]
    )
    completeness = (base_filled + prog_comp) / 6.0

    if not inst_domains:
        return 50.0, round(completeness, 3), ["missing_institution_domains"]

    if edu_fields:
        overlap = len(inst_domains & edu_fields)
        domain_match = min(1.0, overlap / max(1, min(len(inst_domains), len(edu_fields))))
    else:
        domain_match = 0.0
        flags.append(f"{profile.official_id}:missing_education_fields")

    depth_score = min(1.0, max(0.0, profile.relevant_years) / 10.0)
    if profile.total_career_years > 0:
        ratio_score = min(1.0, max(0.0, profile.relevant_years) / profile.total_career_years)
    else:
        ratio_score = 0.0
        flags.append(f"{profile.official_id}:missing_career_years")
    experience_score = 0.60 * depth_score + 0.40 * ratio_score

    level_w = _LEVEL_WEIGHTS.get(profile.education_level.strip().lower(), 0.70)
    academic_score = level_w * (0.50 + 0.50 * domain_match)

    w_pq = max(0.0, min(0.30, program_quality_weight))
    rem = 1.0 - w_pq
    w_dom = rem * (0.45 / 0.85)
    w_exp = rem * (0.30 / 0.85)
    w_aca = rem * (0.10 / 0.85)

    if prog_quality is not None:
        raw_score = 100.0 * (
            w_dom * domain_match
            + w_exp * experience_score
            + w_aca * academic_score
            + w_pq * prog_quality
        )
    else:
        # Re-normalize without penalizing missing historical ranking data
        base_sum = w_dom + w_exp + w_aca
        raw_score = 100.0 * (
            (w_dom * domain_match + w_exp * experience_score + w_aca * academic_score) / base_sum
        )

    if domain_match == 0.0 and profile.relevant_years < 2.0:
        flags.append(f"{profile.official_id}:non_technocratic_mismatch")

    # Credential integrity checks (unverified S2/S3 campus, missing S1/D3 record, unaccredited penalty)
    lvl_norm = profile.education_level.strip().lower()
    if lvl_norm in {"master", "doctorate"}:
        if not profile.education_records:
            flags.append(f"{profile.official_id}:unverified_postgraduate_institution")
        else:
            rec_levels = {er.level.strip().lower() for er in profile.education_records}
            if rec_levels & {"master", "doctorate"} and not (rec_levels & {"bachelor", "diploma"}):
                flags.append(f"{profile.official_id}:missing_undergraduate_record")

    unacc_count = sum(
        1
        for er in profile.education_records
        if er.accreditation_tier
        and _ACCREDITATION_SCORES.get(er.accreditation_tier.strip().lower(), 1.0) <= 0.25
    )
    if unacc_count > 0:
        raw_score = max(0.0, raw_score - 15.0)

    return round(raw_score, 2), round(completeness, 3), flags


def evaluate_technocracy(
    profiles: Iterable[OfficialProfile],
    program_quality_weight: float = 0.15,
) -> ModuleScore:
    """Evaluate aggregate technocratic competency across a set of officials."""
    items = list(profiles)
    if not items:
        return ModuleScore(
            module="technocracy",
            score=50.0,
            completeness=0.0,
            flags=("no_official_profiles",),
            details={"count": 0, "per_official": {}},
            sources=(),
        )

    per_official: dict[str, dict] = {}
    scores: list[float] = []
    completeness_vals: list[float] = []
    all_flags: list[str] = []
    extra_sources: list[str] = []

    level_counts: dict[str, int] = {}
    accred_counts: dict[str, int] = {"A": 0, "B": 0, "C": 0, "unaccredited": 0, "unverified": 0}
    non_degree_members = 0
    unaccredited_members = 0

    for p in items:
        sc, comp, fl = score_official_technocracy(p, program_quality_weight=program_quality_weight)
        scores.append(sc)
        completeness_vals.append(comp)
        all_flags.extend(fl)

        lvl = (p.education_level or "unknown").strip().lower()
        level_counts[lvl] = level_counts.get(lvl, 0) + 1
        if lvl not in {"diploma", "bachelor", "master", "doctorate"}:
            non_degree_members += 1

        if not p.education_records:
            accred_counts["unverified"] += 1
        else:
            has_unacc = False
            best_tier = "unverified"
            for er in p.education_records:
                if er.ranking_source_url and er.ranking_source_url not in extra_sources:
                    extra_sources.append(er.ranking_source_url)
                t_raw = (er.accreditation_tier or "").strip().lower()
                if t_raw in {"unaccredited", "tidak_terakreditasi"}:
                    has_unacc = True
                elif t_raw in {"a", "unggul"}:
                    best_tier = "A"
                elif t_raw in {"b", "baik_sekali", "baik sekali"} and best_tier not in {"A"}:
                    best_tier = "B"
                elif t_raw in {"c", "baik"} and best_tier not in {"A", "B"}:
                    best_tier = "C"
            if has_unacc:
                accred_counts["unaccredited"] += 1
                unaccredited_members += 1
            else:
                accred_counts[best_tier] += 1

        per_official[p.official_id] = {
            "name": p.name,
            "role": p.role,
            "education_level": lvl,
            "score": sc,
            "completeness": comp,
            "flags": fl,
        }

    total_n = len(items)
    non_degree_share = non_degree_members / total_n
    unaccredited_share = unaccredited_members / total_n
    roster_penalty = 0.0
    if total_n >= 2 and non_degree_share >= 0.30:
        roster_penalty += 10.0
        all_flags.append(f"high_non_degree_member_share({non_degree_members}/{total_n})")
    if unaccredited_members > 0:
        roster_penalty += min(20.0, 12.0 * unaccredited_share + 5.0)
        all_flags.append(f"unaccredited_member_credentials({unaccredited_members}/{total_n})")

    mean_score = max(0.0, (sum(scores) / total_n) - roster_penalty)
    mean_comp = sum(completeness_vals) / total_n
    base_sources = list(collect_sources(items))
    for s in extra_sources:
        if s not in base_sources:
            base_sources.append(s)

    roster_composition = {
        "total_members": total_n,
        "level_distribution": level_counts,
        "accreditation_distribution": accred_counts,
        "non_degree_member_share": round(non_degree_share, 3),
        "unaccredited_member_share": round(unaccredited_share, 3),
    }

    return ModuleScore(
        module="technocracy",
        score=round(mean_score, 2),
        completeness=round(mean_comp, 3),
        flags=tuple(all_flags),
        details={
            "count": total_n,
            "roster_composition": roster_composition,
            "per_official": per_official,
        },
        sources=tuple(base_sources),
    )
