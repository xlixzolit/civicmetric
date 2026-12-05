"""Human-readable Markdown and machine-readable JSON audit report generators."""

from __future__ import annotations

from dataclasses import asdict
import json

from .composite import CompositeAuditResult


def to_json(result: CompositeAuditResult, indent: int = 2) -> str:
    """Serialize a CompositeAuditResult into formatted JSON."""
    payload = asdict(result)
    return json.dumps(payload, indent=indent, ensure_ascii=False)


def to_markdown(result: CompositeAuditResult) -> str:
    """Render a transparent Markdown audit report with formulas, flags, veto caps, and provenance."""
    lines: list[str] = [
        f"# CivicMetric Audit Report: {result.entity_name}",
        "",
        f"- **Composite Score ({result.aggregation_method}):** `{result.composite_score:.2f} / 100` (`{result.risk_tier}`)",
        f"- **Aggregation Comparison:** Geometric `{result.geometric_score:.2f}` vs Linear `{result.linear_score:.2f}`",
        f"- **Data Confidence / Completeness:** `{result.confidence_score:.1f}%`",
    ]

    if result.veto_reasons:
        lines.append(f"- **Hard Veto Risk Cap Active:** `{', '.join(result.veto_reasons)}`")

    sens = result.sensitivity
    if sens and sens.get("trials", 0) > 0:
        lines.append(
            f"- **Sensitivity (±{sens['perturbation_pct']}% weight perturbation, "
            f"n={sens['trials']}):** range `{sens['min']:.2f}–{sens['max']:.2f}` "
            f"(sd={sens['stdev']:.2f}, tier_stable={sens['stable_tier']})"
        )

    lines.extend(
        [
            "",
            "## Module Breakdown",
            "",
            "| Module | Score (/100) | Completeness | Weight | Flags |",
            "|---|---:|---:|---:|---|",
        ]
    )

    for name, ms in result.module_scores.items():
        w = result.weights_used.get(name, 0.0)
        flag_str = ", ".join(ms.flags[:3]) if ms.flags else "none"
        if len(ms.flags) > 3:
            flag_str += f" (+{len(ms.flags) - 3} more)"
        lines.append(
            f"| `{name}` | {ms.score:.2f} | {ms.completeness * 100:.0f}% | {w:.2f} | {flag_str} |"
        )

    lines.extend(["", "## Statistical & Governance Flags", ""])
    if result.all_flags:
        for fl in result.all_flags:
            lines.append(f"- `{fl}`")
    else:
        lines.append("- None detected.")

    lines.extend(["", "## Evidence Sources", ""])
    if result.all_sources:
        for src in result.all_sources:
            lines.append(f"- {src}")
    else:
        lines.append("- No external source URLs provided.")

    lines.extend(
        [
            "",
            "> **Methodology Note:** CivicMetric flags statistical anomalies and structural risk "
            "indicators from public data for further human/journalistic verification. "
            "It does not constitute legal proof of wrongdoing.",
        ]
    )
    return "\n".join(lines) + "\n"
