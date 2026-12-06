"""Human-readable Markdown and machine-readable JSON audit report generators."""

from __future__ import annotations

from dataclasses import asdict
import json
import os

from .composite import CompositeAuditResult

_ANSI = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "red": "\033[31m",
    "green": "\033[32m",
    "yellow": "\033[33m",
    "cyan": "\033[36m",
    "bright_red": "\033[91m",
    "bright_green": "\033[92m",
    "bright_yellow": "\033[93m",
}


def _c(text: str, *styles: str, enabled: bool = True) -> str:
    if not enabled or not styles:
        return text
    prefix = "".join(_ANSI.get(s, "") for s in styles)
    return f"{prefix}{text}{_ANSI['reset']}"


def _score_color(score: float) -> str:
    if score >= 80.0:
        return "bright_green"
    if score >= 60.0:
        return "bright_yellow"
    if score >= 40.0:
        return "yellow"
    return "bright_red"


def _bar(score: float, width: int = 18, enabled: bool = True) -> str:
    clamped = max(0.0, min(100.0, score))
    filled = int(round((clamped / 100.0) * width))
    empty = width - filled
    col = _score_color(clamped)
    return _c("█" * filled, col, enabled=enabled) + _c("░" * empty, "dim", enabled=enabled)


def to_terminal(result: CompositeAuditResult, color: bool = True) -> str:
    """Render a clean, high-contrast ANSI terminal report with Unicode bars and boxes."""
    use_color = color and not os.environ.get("NO_COLOR")
    tier_col = {
        "low_risk": "bright_green",
        "moderate_risk": "bright_yellow",
        "elevated_risk": "yellow",
        "high_risk": "bright_red",
    }.get(result.risk_tier, "cyan")
    tier_label = result.risk_tier.replace("_", " ").upper()

    width = 74
    top = _c("┌" + "─" * (width - 2) + "┐", "dim", enabled=use_color)
    sep = _c("├" + "─" * (width - 2) + "┤", "dim", enabled=use_color)
    bot = _c("└" + "─" * (width - 2) + "┘", "dim", enabled=use_color)

    title = f"CIVICMETRIC AUDIT  ·  {result.entity_name}"
    if len(title) > width - 4:
        title = title[: width - 7] + "..."

    lines: list[str] = [
        top,
        "│ " + _c(title.ljust(width - 4), "bold", "cyan", enabled=use_color) + " │",
        sep,
    ]

    score_line = (
        f"Composite ({result.aggregation_method}): "
        + _c(f"{result.composite_score:5.2f}/100", "bold", _score_color(result.composite_score), enabled=use_color)
        + "  "
        + _bar(result.composite_score, 20, enabled=use_color)
        + "  "
        + _c(f"[{tier_label}]", "bold", tier_col, enabled=use_color)
    )
    lines.append("  " + score_line)

    meta = (
        f"Confidence: {result.confidence_score:.1f}%   "
        f"Geom/Lin: {result.geometric_score:.2f} / {result.linear_score:.2f}"
    )
    sens = result.sensitivity
    if sens and sens.get("trials", 0) > 0:
        meta += f"   Sens(±{sens['perturbation_pct']}%): {sens['min']:.1f}–{sens['max']:.1f}"
    lines.append("  " + _c(meta, "dim", enabled=use_color))

    if result.veto_reasons:
        lines.append(
            "  "
            + _c("⚠ HARD VETO CAP: ", "bold", "bright_red", enabled=use_color)
            + _c(", ".join(result.veto_reasons), "red", enabled=use_color)
        )

    lines.append(sep)
    header = f"  {'MODULE':<13} {'SCORE':<25} {'DATA':>5}  {'KEY SIGNAL'}"
    lines.append(_c(header, "bold", enabled=use_color))

    for name, ms in result.module_scores.items():
        comp_txt = f"{ms.completeness * 100:3.0f}%"
        if ms.completeness == 0.0:
            bar_txt = _c("·" * 16 + "  n/a ", "dim", enabled=use_color)
            flag_txt = _c("no data (excluded)", "dim", enabled=use_color)
        else:
            bar_txt = _bar(ms.score, 16, enabled=use_color) + " " + _c(
                f"{ms.score:5.1f}", "bold", _score_color(ms.score), enabled=use_color
            )
            if ms.flags:
                extra = f" (+{len(ms.flags) - 1})" if len(ms.flags) > 1 else ""
                flag_txt = _c(ms.flags[0][:34] + extra, "yellow", enabled=use_color)
            else:
                flag_txt = _c("clean", "green", enabled=use_color)
        lines.append(f"  {name:<13} {bar_txt}  {comp_txt:>4}  {flag_txt}")

    lines.append(sep)
    active_flags = [f for f in result.all_flags if not f.startswith("no_")]
    lines.append("  " + _c(f"FLAGS ({len(active_flags)})", "bold", enabled=use_color))
    if active_flags:
        for fl in active_flags[:10]:
            lines.append("   " + _c("•", "bright_red", enabled=use_color) + f" {fl}")
        if len(active_flags) > 10:
            lines.append("   " + _c(f"... +{len(active_flags) - 10} more flags (use --format json)", "dim", enabled=use_color))
    else:
        lines.append("   " + _c("✓ No statistical anomalies flagged.", "green", enabled=use_color))

    lines.append("  " + _c(f"SOURCES ({len(result.all_sources)})", "bold", enabled=use_color))
    for src in result.all_sources[:4]:
        lines.append("   " + _c(f"- {src}", "dim", enabled=use_color))
    if len(result.all_sources) > 4:
        lines.append("   " + _c(f"... +{len(result.all_sources) - 4} more sources", "dim", enabled=use_color))

    lines.append(bot)
    lines.append(
        _c(
            "  Note: Red-flag screening only — absence of flags does not prove integrity "
            "(self-reported disclosures like LHKPN may be incomplete).",
            "dim",
            enabled=use_color,
        )
    )
    return "\n".join(lines) + "\n"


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
            "> **Methodology Note:** CivicMetric is a red-flag screening tool for human/journalistic "
            "verification — not legal proof of wrongdoing, and absence of flags does not guarantee "
            "integrity (self-reported disclosures such as LHKPN may be incomplete or under-valued).",
        ]
    )
    return "\n".join(lines) + "\n"
