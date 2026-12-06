"""Zero-dependency Model Context Protocol (MCP) server for civicmetric (stdio JSON-RPC 2.0).

Allows AI assistants (Claude Desktop, Antigravity, Cursor, Windsurf, etc.) to call
civicmetric's public-finance auditing, collusion detection, ex-ante screening,
LHKPN wealth analysis, and Indonesian entity resolution tools directly.

Run via:
    civicmetric-mcp
    # or:
    python3 -m civicmetric.mcp_server
"""

from __future__ import annotations

from dataclasses import asdict
import json
import sys
from typing import Any

from . import __version__
from .entity import resolve_entities
from .fiscal import evaluate_fiscal_audit
from .optimize import optimize_audit_allocation, simulate_budget_reallocation
from .prevention import screen_pre_appointment, screen_pretender_packages
from .schemas import (
    BackgroundSignal,
    FiscalTransaction,
    OfficialProfile,
    RelationEdge,
    WealthRecord,
    WealthSnapshot,
    parse_currency,
)
from .wealth import evaluate_wealth_delta

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "audit_fiscal_transactions",
        "description": (
            "Run forensic statistical audit on public budget or procurement transactions "
            "(Benford D1/D2, vendor HHI, Perpres PBJ Rp100M/Rp200M bunching, Q4 spikes, "
            "bid-rotation cartels, and unit-price markups). Screening indicators only."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transactions": {
                    "type": "array",
                    "description": "List of transaction objects with tx_id, institution, category, amount, month, and optional vendor_id, hps_estimate, bidder_count, submission_days, co_bidders, unit_price.",
                    "items": {"type": "object"},
                },
                "data_granularity": {
                    "type": "string",
                    "enum": ["transaction", "aggregate"],
                    "default": "transaction",
                },
            },
            "required": ["transactions"],
        },
    },
    {
        "name": "screen_pretender_packages",
        "description": (
            "Run Ex-Ante Corruption Prevention gate (PASS / REVIEW / HOLD) on planned RUP/SIRUP "
            "procurement packages before bidding opens."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transactions": {"type": "array", "items": {"type": "object"}},
                "short_window_days": {"type": "integer", "default": 5},
            },
            "required": ["transactions"],
        },
    },
    {
        "name": "screen_pre_appointment",
        "description": (
            "Run Ex-Ante Pre-Appointment screening (PASS / REVIEW / HOLD) evaluating candidate "
            "technocracy fit, graph proximity to active vendors, and verified background records."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidate": {"type": "object"},
                "relations": {"type": "array", "items": {"type": "object"}, "default": []},
                "active_vendors": {"type": "array", "items": {"type": "string"}, "default": []},
                "background_signals": {"type": "array", "items": {"type": "object"}, "default": []},
            },
            "required": ["candidate"],
        },
    },
    {
        "name": "evaluate_wealth_lhkpn",
        "description": (
            "Screen self-reported LHKPN wealth records for unexplained inflow, CAGR, "
            "securities-adjusted capacity, and multi-year jumps."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["records"],
        },
    },
    {
        "name": "resolve_indonesian_entities",
        "description": (
            "Resolve spelling/title variants of Indonesian company (PT/CV/UD) or person names "
            "into canonical IDs for procurement and conflict-of-interest graph linkage."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "names": {"type": "array", "items": {"type": "string"}},
                "entity_type": {"type": "string", "enum": ["company", "person"], "default": "company"},
                "threshold": {"type": "number", "default": 0.85},
            },
            "required": ["names"],
        },
    },
    {
        "name": "optimize_audit_allocation",
        "description": (
            "Solve exact 0/1 Knapsack audit allocation maximizing expected recoverable risk value "
            "under finite auditor hours."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidates": {"type": "array", "items": {"type": "object"}},
                "max_hours": {"type": "integer", "default": 40},
            },
            "required": ["candidates"],
        },
    },
]


def _to_txs(raw_list: list[dict[str, Any]]) -> list[FiscalTransaction]:
    txs: list[FiscalTransaction] = []
    for i, t in enumerate(raw_list, start=1):
        amt = parse_currency(t.get("amount")) or 0.0
        if amt <= 0:
            continue
        txs.append(
            FiscalTransaction(
                tx_id=str(t.get("tx_id") or f"TX-{i}"),
                institution=str(t.get("institution") or "Public Agency"),
                region=str(t.get("region") or "Indonesia"),
                category=str(t.get("category") or "general"),
                amount=amt,
                month=int(t.get("month") or 6),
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
                co_bidders=tuple(t.get("co_bidders") or ()),
                unit_price=parse_currency(t.get("unit_price")),
                source_url=str(t.get("source_url") or ""),
            )
        )
    return txs


def _call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "audit_fiscal_transactions":
        txs = _to_txs(args.get("transactions", []))
        res = evaluate_fiscal_audit(txs, data_granularity=args.get("data_granularity", "transaction"))
        return asdict(res)

    if name == "screen_pretender_packages":
        txs = _to_txs(args.get("transactions", []))
        return screen_pretender_packages(txs, short_window_days=int(args.get("short_window_days", 5)))

    if name == "screen_pre_appointment":
        c = args["candidate"]
        cand = OfficialProfile(
            official_id=str(c.get("official_id") or "CAND-1"),
            name=str(c.get("name") or "Candidate"),
            institution=str(c.get("institution") or "Public Agency"),
            role=str(c.get("role") or "Official"),
            institution_domains=tuple(c.get("institution_domains") or ()),
            education_fields=tuple(c.get("education_fields") or ()),
            education_level=str(c.get("education_level") or "bachelor"),
            relevant_years=float(c.get("relevant_years") or 0.0),
            total_career_years=float(c.get("total_career_years") or 0.0),
            source_url=str(c.get("source_url") or ""),
        )
        rels = [
            RelationEdge(
                source_id=str(e["source_id"]),
                target_id=str(e["target_id"]),
                relation_type=str(e.get("relation_type") or "VENDOR_LINK"),
                weight=float(e.get("weight", 1.0)),
                source_url=str(e.get("source_url") or ""),
            )
            for e in args.get("relations", [])
        ]
        sigs = [
            BackgroundSignal(
                official_id=str(s["official_id"]),
                category=str(s["category"]),
                severity=float(s["severity"]),
                description=str(s.get("description") or ""),
                year=int(s.get("year") or 2026),
                source_url=str(s.get("source_url") or ""),
            )
            for s in args.get("background_signals", [])
        ]
        return screen_pre_appointment(
            cand,
            relations=rels,
            active_vendors=args.get("active_vendors", []),
            background_signals=sigs,
        )

    if name == "evaluate_wealth_lhkpn":
        recs = [
            WealthRecord(
                official_id=str(w["official_id"]),
                wealth_before=float(parse_currency(w["wealth_before"]) or 0.0),
                wealth_after=float(parse_currency(w["wealth_after"]) or 0.0),
                years_in_office=float(w.get("years_in_office") or 1.0),
                estimated_official_income_total=float(
                    parse_currency(w.get("estimated_official_income_total")) or 360_000_000.0
                ),
                securities_value=parse_currency(w.get("securities_value")),
                snapshots=tuple(
                    WealthSnapshot(
                        year=int(s["year"]),
                        total_wealth=float(parse_currency(s["total_wealth"]) or 0.0),
                        securities_value=parse_currency(s.get("securities_value")),
                    )
                    for s in w.get("snapshots", [])
                ),
                source_url=str(w.get("source_url") or ""),
                verifiability="self_reported",
            )
            for w in args.get("records", [])
        ]
        return asdict(evaluate_wealth_delta(recs))

    if name == "resolve_indonesian_entities":
        mapping = resolve_entities(
            args.get("names", []),
            entity_type=str(args.get("entity_type") or "company"),
            threshold=float(args.get("threshold", 0.85)),
        )
        return {"resolved_mapping": mapping}

    if name == "optimize_audit_allocation":
        return optimize_audit_allocation(
            args.get("candidates", []),
            max_hours=int(args.get("max_hours", 40)),
        )

    raise ValueError(f"Unknown tool: {name}")


def handle_request(req: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single MCP JSON-RPC 2.0 request dict and return response dict (or None for notifications)."""
    method = req.get("method")
    req_id = req.get("id")

    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "civicmetric-mcp", "version": __version__},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = req.get("params") or {}
        tool_name = params.get("name", "")
        tool_args = params.get("arguments") or {}
        try:
            payload = _call_tool(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2, ensure_ascii=False)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> int:
    """Run MCP stdio server loop reading newline-delimited JSON-RPC 2.0 messages."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
