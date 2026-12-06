"""Command-line interface for civicmetric."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

from .adapters import (
    apbn_lines_to_transactions,
    djpk_lines_to_transactions,
    load_apbn_budget,
    load_djpk_apbd,
    load_lhkpn_records,
    load_lpse_procurement,
    load_ocds_releases,
)
from .background import evaluate_background
from .composite import compute_composite_index
from .fiscal import evaluate_fiscal_audit
from .network import evaluate_network_risk
from .optimize import optimize_audit_allocation
from .policy import evaluate_policies
from .prevention import screen_pre_appointment, screen_pretender_packages
from .report import to_json, to_markdown, to_terminal
from .schemas import (
    BackgroundSignal,
    EducationRecord,
    FiscalTransaction,
    OfficialProfile,
    PolicyProgram,
    RelationEdge,
    WealthRecord,
    WealthSnapshot,
    parse_currency,
)
from .technocracy import evaluate_technocracy
from .wealth import evaluate_wealth_delta


def _parse_opt_int(val: str | int | None) -> int | None:
    if val is None:
        return None
    text = str(val).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def load_fiscal_csv(path: Path) -> list[FiscalTransaction]:
    """Load public budget/procurement transactions from a CSV file."""
    txs: list[FiscalTransaction] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=1):
            amount = parse_currency(row.get("amount"))
            if amount is None or amount <= 0:
                continue
            hps = parse_currency(row.get("hps_estimate"))
            month = _parse_opt_int(row.get("month")) or 1
            txs.append(
                FiscalTransaction(
                    tx_id=row.get("tx_id") or f"TX-{idx}",
                    institution=row.get("institution", "unknown"),
                    region=row.get("region", "national"),
                    category=row.get("category", "general"),
                    amount=amount,
                    month=month,
                    vendor_id=(row.get("vendor_id") or "").strip() or None,
                    hps_estimate=hps,
                    bidder_count=_parse_opt_int(row.get("bidder_count")),
                    registered_bidders=_parse_opt_int(row.get("registered_bidders")),
                    submission_days=_parse_opt_int(row.get("submission_days")),
                    procurement_method=(row.get("procurement_method") or "").strip() or None,
                    co_bidders=tuple(
                        b.strip()
                        for b in (row.get("co_bidders") or "").replace(";", ",").split(",")
                        if b.strip()
                    ),
                    unit_price=parse_currency(row.get("unit_price")),
                    source_url=(row.get("source_url") or "").strip(),
                )
            )
    return txs


def load_bundle_json(path: Path) -> dict:
    """Load a full multi-module audit bundle from JSON."""
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def run_bundle_audit(bundle: dict):
    """Execute all 6 modules on a structured JSON bundle and return CompositeAuditResult."""
    entity_name = bundle.get("entity_name", "Unnamed Entity")

    officials = [
        OfficialProfile(
            official_id=o["official_id"],
            name=o["name"],
            institution=o.get("institution", entity_name),
            role=o.get("role", ""),
            institution_domains=tuple(o.get("institution_domains", ())),
            education_fields=tuple(o.get("education_fields", ())),
            education_level=o.get("education_level", "bachelor"),
            relevant_years=float(o.get("relevant_years", 0.0)),
            total_career_years=float(o.get("total_career_years", 0.0)),
            education_records=tuple(
                EducationRecord(
                    institution_name=er["institution_name"],
                    program_name=er.get("program_name", ""),
                    level=er.get("level", o.get("education_level", "bachelor")),
                    enrollment_year=int(er["enrollment_year"]) if er.get("enrollment_year") is not None else None,
                    accreditation_tier=er.get("accreditation_tier"),
                    program_rank_percentile=(
                        float(er["program_rank_percentile"])
                        if er.get("program_rank_percentile") is not None
                        else None
                    ),
                    ranking_source_url=er.get("ranking_source_url", ""),
                )
                for er in o.get("education_records", [])
            ),
            source_url=o.get("source_url", ""),
        )
        for o in bundle.get("officials", [])
    ]

    policies = [
        PolicyProgram(
            program_id=p["program_id"],
            name=p["name"],
            institution=p.get("institution", entity_name),
            budget_allocated=float(parse_currency(p.get("budget_allocated")) or 0.0),
            budget_realized=float(parse_currency(p.get("budget_realized")) or 0.0),
            target_metric=float(p["target_metric"]),
            actual_metric=float(p["actual_metric"]),
            baseline_metric=float(p["baseline_metric"]) if p.get("baseline_metric") is not None else None,
            higher_is_better=bool(p.get("higher_is_better", True)),
            metric_type=p.get("metric_type", "independent_outcome"),
            control_baseline_metric=(
                float(p["control_baseline_metric"])
                if p.get("control_baseline_metric") is not None
                else None
            ),
            control_actual_metric=(
                float(p["control_actual_metric"])
                if p.get("control_actual_metric") is not None
                else None
            ),
            source_url=p.get("source_url", ""),
        )
        for p in bundle.get("policies", [])
    ]

    edges = [
        RelationEdge(
            source_id=e["source_id"],
            target_id=e["target_id"],
            relation_type=e["relation_type"],
            weight=float(e.get("weight", 1.0)),
            source_url=e.get("source_url", ""),
        )
        for e in bundle.get("relations", [])
    ]

    signals = [
        BackgroundSignal(
            official_id=s["official_id"],
            category=s["category"],
            severity=float(s["severity"]),
            description=s.get("description", ""),
            year=int(s.get("year", 2026)),
            source_url=s.get("source_url", ""),
        )
        for s in bundle.get("background_signals", [])
    ]

    wealth = [
        WealthRecord(
            official_id=w["official_id"],
            wealth_before=float(parse_currency(w["wealth_before"]) or 0.0),
            wealth_after=float(parse_currency(w["wealth_after"]) or 0.0),
            years_in_office=float(w["years_in_office"]),
            estimated_official_income_total=float(
                parse_currency(w["estimated_official_income_total"]) or 0.0
            ),
            peer_group=w.get("peer_group", "default"),
            cash_before=parse_currency(w.get("cash_before")),
            cash_after=parse_currency(w.get("cash_after")),
            debt_before=parse_currency(w.get("debt_before")),
            debt_after=parse_currency(w.get("debt_after")),
            securities_value=parse_currency(w.get("securities_value")),
            snapshots=tuple(
                WealthSnapshot(
                    year=int(s["year"]),
                    total_wealth=float(parse_currency(s["total_wealth"]) or 0.0),
                    cash_equivalents=parse_currency(s.get("cash_equivalents")),
                    property_assets=parse_currency(s.get("property_assets")),
                    securities_value=parse_currency(s.get("securities_value")),
                    debt=parse_currency(s.get("debt")),
                )
                for s in w.get("snapshots", [])
            ),
            source_url=w.get("source_url", ""),
        )
        for w in bundle.get("wealth_records", [])
    ]

    fiscal = [
        FiscalTransaction(
            tx_id=t["tx_id"],
            institution=t.get("institution", entity_name),
            region=t.get("region", "national"),
            category=t.get("category", "general"),
            amount=float(parse_currency(t["amount"]) or 0.0),
            month=int(t.get("month", 1)),
            vendor_id=t.get("vendor_id"),
            hps_estimate=parse_currency(t.get("hps_estimate")),
            bidder_count=int(t["bidder_count"]) if t.get("bidder_count") is not None else None,
            registered_bidders=(
                int(t["registered_bidders"]) if t.get("registered_bidders") is not None else None
            ),
            submission_days=(
                int(t["submission_days"]) if t.get("submission_days") is not None else None
            ),
            procurement_method=t.get("procurement_method"),
            co_bidders=tuple(t.get("co_bidders", ())),
            unit_price=parse_currency(t.get("unit_price")),
            source_url=t.get("source_url", ""),
        )
        for t in bundle.get("fiscal_transactions", [])
    ]

    official_ids = [o.official_id for o in officials]
    sensitive_ids = list(bundle.get("sensitive_targets", []))
    if not sensitive_ids:
        sensitive_ids = sorted({t.vendor_id for t in fiscal if t.vendor_id})

    modules = [
        evaluate_technocracy(officials),
        evaluate_policies(policies),
        evaluate_network_risk(
            edges,
            official_ids,
            sensitive_ids,
            verified_clean=bool(bundle.get("network_verified_clean", False)),
            transactions=fiscal,
        ),
        evaluate_background(
            signals,
            official_ids,
            verified_clean=bool(bundle.get("background_verified_clean", False)),
        ),
        evaluate_wealth_delta(wealth),
        evaluate_fiscal_audit(
            fiscal,
            data_granularity=bundle.get("fiscal_granularity", "transaction"),
            market_context=bundle.get("market_context", "open_market"),
            local_supplier_count=(
                int(bundle["local_supplier_count"])
                if bundle.get("local_supplier_count") is not None
                else None
            ),
        ),
    ]
    return compute_composite_index(
        entity_name=entity_name,
        modules=modules,
        weights=bundle.get("weights"),
        aggregation=bundle.get("aggregation", "geometric"),
    )


def main(argv: list[str] | None = None) -> int:
    from . import __version__

    parser = argparse.ArgumentParser(
        prog="civicmetric",
        description="Open-source mathematical toolkit for public fiscal & governance auditing.",
    )
    parser.add_argument("-v", "--version", action="version", version=f"civicmetric {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_fiscal = sub.add_parser("fiscal", help="Run statistical fiscal audit on a CSV file.")
    p_fiscal.add_argument("csv_path", type=Path, help="Path to budget/procurement CSV file.")
    p_fiscal.add_argument("--entity", default="Public Budget", help="Entity/region name.")
    p_fiscal.add_argument("--format", choices=["auto", "terminal", "markdown", "json"], default="auto")
    p_fiscal.add_argument("-o", "--output", type=Path, default=None, help="Optional output file path.")

    p_audit = sub.add_parser("audit", help="Run full 6-module governance audit on a JSON bundle.")
    p_audit.add_argument("json_path", type=Path, help="Path to audit bundle JSON file.")
    p_audit.add_argument("--format", choices=["auto", "terminal", "markdown", "json"], default="auto")
    p_audit.add_argument("-o", "--output", type=Path, default=None, help="Optional output file path.")

    p_djpk = sub.add_parser(
        "djpk",
        help="Parse & audit an official DJPK Kemenkeu APBD SpreadsheetML (.xls) export.",
    )
    p_djpk.add_argument("xls_path", type=Path, help="Path to DJPK APBD .xls file.")
    p_djpk.add_argument("--entity", default="DJPK APBD", help="Region/entity label.")
    p_djpk.add_argument("--format", choices=["auto", "terminal", "markdown", "json"], default="auto")
    p_djpk.add_argument("-o", "--output", type=Path, default=None, help="Optional output file path.")

    p_ocds = sub.add_parser(
        "ocds",
        help="Parse & audit an Open Contracting Data Standard (OCDS) JSON release package.",
    )
    p_ocds.add_argument("json_path", type=Path, help="Path to OCDS JSON file.")
    p_ocds.add_argument("--entity", default="OCDS Procurement", help="Entity/buyer label.")
    p_ocds.add_argument("--format", choices=["auto", "terminal", "markdown", "json"], default="auto")
    p_ocds.add_argument("-o", "--output", type=Path, default=None, help="Optional output file path.")

    p_lpse = sub.add_parser(
        "lpse",
        help="Parse & audit an Indonesia LPSE / SIRUP LKPP / Opentender CSV or JSON export.",
    )
    p_lpse.add_argument("lpse_path", type=Path, help="Path to LPSE/SIRUP CSV or JSON file.")
    p_lpse.add_argument("--entity", default="LPSE Procurement", help="Agency/satker label.")
    p_lpse.add_argument("--format", choices=["auto", "terminal", "markdown", "json"], default="auto")
    p_lpse.add_argument("-o", "--output", type=Path, default=None, help="Optional output file path.")

    p_apbn = sub.add_parser(
        "apbn",
        help="Parse & audit an Indonesian Central Government APBN (Kemenkeu/DJA) CSV or JSON export.",
    )
    p_apbn.add_argument("apbn_path", type=Path, help="Path to APBN CSV or JSON file.")
    p_apbn.add_argument("--entity", default="APBN Kemenkeu", help="Central budget / ministry label.")
    p_apbn.add_argument("--format", choices=["auto", "terminal", "markdown", "json"], default="auto")
    p_apbn.add_argument("-o", "--output", type=Path, default=None, help="Optional output file path.")

    p_lhkpn = sub.add_parser(
        "lhkpn",
        help="Screen e-Announcement LHKPN KPK CSV/JSON wealth disclosures (self-reported).",
    )
    p_lhkpn.add_argument("lhkpn_path", type=Path, help="Path to e-LHKPN CSV or JSON file.")
    p_lhkpn.add_argument("--entity", default="LHKPN Screening", help="Official or agency label.")
    p_lhkpn.add_argument("--format", choices=["auto", "terminal", "markdown", "json"], default="auto")
    p_lhkpn.add_argument("-o", "--output", type=Path, default=None, help="Optional output file path.")

    p_screen = sub.add_parser(
        "screen",
        help="Run Ex-Ante Corruption Prevention gate on RUP/SIRUP CSV/JSON before tender opens.",
    )
    p_screen.add_argument("screen_path", type=Path, help="Path to RUP/SIRUP/LPSE CSV or JSON file.")
    p_screen.add_argument("--short-window-days", type=int, default=5, help="Minimum healthy submission window.")
    p_screen.add_argument("--format", choices=["auto", "terminal", "markdown", "json"], default="auto")
    p_screen.add_argument("-o", "--output", type=Path, default=None, help="Optional output file path.")

    p_opt = sub.add_parser(
        "optimize",
        help="Solve Optimal Audit Allocation (0/1 Knapsack) under finite auditor hours.",
    )
    p_opt.add_argument("opt_path", type=Path, help="Path to LPSE/SIRUP CSV or JSON file.")
    p_opt.add_argument("--max-hours", type=int, default=40, help="Total auditor hours available.")
    p_opt.add_argument("--format", choices=["auto", "terminal", "markdown", "json"], default="auto")
    p_opt.add_argument("-o", "--output", type=Path, default=None, help="Optional output file path.")

    args = parser.parse_args(argv)

    if args.command == "fiscal":
        txs = load_fiscal_csv(args.csv_path)
        fiscal_mod = evaluate_fiscal_audit(txs)
        res = compute_composite_index(args.entity, [fiscal_mod])
    elif args.command == "djpk":
        lines = load_djpk_apbd(args.xls_path)
        txs = djpk_lines_to_transactions(lines, region=args.entity)
        # DJPK APBD tables are macro aggregates, so disable micro-level Benford false positives
        fiscal_mod = evaluate_fiscal_audit(txs, data_granularity="aggregate")
        res = compute_composite_index(args.entity, [fiscal_mod])
    elif args.command == "ocds":
        txs = load_ocds_releases(args.json_path)
        fiscal_mod = evaluate_fiscal_audit(txs)
        res = compute_composite_index(args.entity, [fiscal_mod])
    elif args.command == "lpse":
        txs = load_lpse_procurement(args.lpse_path)
        fiscal_mod = evaluate_fiscal_audit(txs)
        net_mod = evaluate_network_risk([], [], [], transactions=txs)
        res = compute_composite_index(args.entity, [fiscal_mod, net_mod])
    elif args.command == "apbn":
        lines = load_apbn_budget(args.apbn_path)
        txs = apbn_lines_to_transactions(lines)
        fiscal_mod = evaluate_fiscal_audit(txs, data_granularity="aggregate")
        res = compute_composite_index(args.entity, [fiscal_mod])
    elif args.command == "lhkpn":
        records = load_lhkpn_records(args.lhkpn_path)
        wealth_mod = evaluate_wealth_delta(records)
        res = compute_composite_index(args.entity, [wealth_mod])
    elif args.command == "screen":
        txs = load_lpse_procurement(args.screen_path)
        gate = screen_pretender_packages(txs, short_window_days=args.short_window_days)
        fmt = args.format
        if fmt == "auto":
            fmt = "terminal" if (args.output is None and sys.stdout.isatty()) else "markdown"
        if fmt == "json":
            output = json.dumps(gate, indent=2, ensure_ascii=False)
        else:
            md_lines = [
                "# CivicMetric Ex-Ante Pre-Tender Gate",
                "",
                f"- **Packages:** `{gate['total_packages']}` "
                f"(HOLD: `{gate['hold_count']}`, REVIEW: `{gate['review_count']}`, PASS: `{gate['pass_count']}`)",
                f"- **Value Flagged (HOLD/REVIEW):** `Rp {gate['total_value_at_risk']:,.0f}`",
                "",
                "| Package | Decision | Risk | Ceiling | Reasons |",
                "|---|---|---:|---:|---|",
            ]
            for pkg in gate["packages"]:
                rs = ", ".join(pkg["reasons"]) if pkg["reasons"] else "clean"
                md_lines.append(
                    f"| `{pkg['tx_id']}` | **{pkg['decision']}** | {pkg['risk_score']:.0f} | "
                    f"Rp {pkg['ceiling_value']:,.0f} | {rs} |"
                )
            md_lines.extend(["", f"> {gate['note']}"])
            output = "\n".join(md_lines) + "\n"
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(output, encoding="utf-8")
        else:
            sys.stdout.write(output)
        return 0
    elif args.command == "optimize":
        txs = load_lpse_procurement(args.opt_path)
        gate = screen_pretender_packages(txs)
        candidates = []
        for pkg in gate["packages"]:
            val = pkg["ceiling_value"]
            est_hours = 4 if val < 200_000_000 else (8 if val < 2_000_000_000 else 16)
            candidates.append(
                {
                    "project_id": pkg["tx_id"],
                    "institution": pkg["institution"],
                    "category": pkg["category"],
                    "value": val,
                    "risk_score": max(5.0, pkg["risk_score"]),
                    "audit_hours": est_hours,
                }
            )
        plan = optimize_audit_allocation(candidates, max_hours=args.max_hours)
        fmt = args.format
        if fmt == "auto":
            fmt = "terminal" if (args.output is None and sys.stdout.isatty()) else "markdown"
        if fmt == "json":
            output = json.dumps(plan, indent=2, ensure_ascii=False)
        else:
            md_lines = [
                "# CivicMetric Optimal Audit Allocation Plan",
                "",
                f"- **Solver:** `{plan['solver']}`",
                f"- **Capacity Used:** `{plan['hours_used']} / {plan['max_hours']} hours`",
                f"- **Expected Risk Value Covered:** `Rp {plan['total_expected_risk_value']:,.0f}` "
                f"(`{plan['coverage_pct_of_total_risk']:.1f}%` of total risk)",
                "",
                "| Project | Institution | Value | Risk | Hours | Expected Risk Value |",
                "|---|---|---:|---:|---:|---:|",
            ]
            for sp in plan["selected_projects"]:
                md_lines.append(
                    f"| `{sp['project_id']}` | {sp['institution']} | Rp {sp['value']:,.0f} | "
                    f"{sp['risk_score']:.0f} | {sp['audit_hours']}h | Rp {sp['expected_risk_value']:,.0f} |"
                )
            output = "\n".join(md_lines) + "\n"
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(output, encoding="utf-8")
        else:
            sys.stdout.write(output)
        return 0
    else:
        bundle = load_bundle_json(args.json_path)
        res = run_bundle_audit(bundle)

    fmt = args.format
    if fmt == "auto":
        fmt = "terminal" if (args.output is None and sys.stdout.isatty()) else "markdown"

    if fmt == "json":
        output = to_json(res)
    elif fmt == "terminal":
        output = to_terminal(res, color=(args.output is None))
    else:
        output = to_markdown(res)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
