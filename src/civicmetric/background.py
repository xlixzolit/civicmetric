"""Module 4: Background & Verified Risk Signals — weighted integrity scoring with provenance."""

from __future__ import annotations

from typing import Iterable

from .schemas import BackgroundSignal, ModuleScore, collect_sources

_CATEGORY_MULTIPLIERS: dict[str, float] = {
    "legal_conviction": 1.00,
    "procurement_blacklist": 0.90,
    "audit_finding": 0.70,
    "ethics_sanction": 0.60,
    "transparency_award": -0.25,
}


def evaluate_background(
    signals: Iterable[BackgroundSignal],
    official_ids: Iterable[str] | None = None,
    verified_clean: bool = False,
) -> ModuleScore:
    """Evaluate verified background records for a set of officials.

    Starts from a neutral-clean baseline of 100.0 and applies weighted risk penalties
    (or small positive adjustments for verified integrity awards).
    When `signals` is empty and `verified_clean=False`, completeness is 0.0 so missing
    background verification does not artificially inflate the composite score.
    """
    items = list(signals)
    officials = list(official_ids) if official_ids is not None else sorted({s.official_id for s in items})

    if not items and not verified_clean:
        return ModuleScore(
            module="background",
            score=50.0,
            completeness=0.0,
            flags=("no_background_data",),
            details={"signal_count": 0, "per_official": {}},
            sources=(),
        )

    if not items and verified_clean:
        return ModuleScore(
            module="background",
            score=100.0,
            completeness=0.80,
            flags=("verified_no_adverse_signals",),
            details={"signal_count": 0, "per_official": {oid: 100.0 for oid in officials}},
            sources=(),
        )

    sourced_ratio = sum(1 for s in items if s.source_url) / len(items)
    flags: list[str] = []
    if sourced_ratio < 1.0:
        flags.append("unsourced_background_signals")

    penalties: dict[str, float] = {oid: 0.0 for oid in officials}
    for s in items:
        penalties.setdefault(s.official_id, 0.0)
        mult = _CATEGORY_MULTIPLIERS.get(s.category.strip().lower(), 0.50)
        # Unsourced adverse signals carry half weight and trigger a warning
        evidence_factor = 1.0 if s.source_url else 0.5
        impact = 45.0 * abs(s.severity) * mult * evidence_factor
        penalties[s.official_id] += impact
        if mult > 0 and s.severity >= 0.5:
            flags.append(f"{s.official_id}:{s.category}({s.year})")

    per_official = {
        oid: round(max(0.0, min(100.0, 100.0 - pen)), 2) for oid, pen in penalties.items()
    }
    avg_score = sum(per_official.values()) / max(1, len(per_official))

    return ModuleScore(
        module="background",
        score=round(avg_score, 2),
        completeness=round(0.40 + 0.60 * sourced_ratio, 3),
        flags=tuple(flags),
        details={"signal_count": len(items), "per_official": per_official},
        sources=collect_sources(items),
    )
