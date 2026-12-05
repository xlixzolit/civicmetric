"""Adapter for DJPK Kemenkeu APBD SpreadsheetML (.xls) exports.

DJPK Kemenkeu (https://djpk.kemenkeu.go.id/portal/data/apbd) serves regional budget
exports as Excel 2003 SpreadsheetML XML with a `.xls` extension. Standard CSV/xlsx
readers fail on this format; this zero-dependency parser reads it directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import xml.etree.ElementTree as ET

from ..schemas import FiscalTransaction, parse_currency

_SS_NS = {"ss": "urn:schemas-microsoft-com:office:spreadsheet"}

# Aggregate parent rows in DJPK APBD tables that should not be double-counted with leaf items
_AGGREGATE_ACCOUNTS = {
    "pendapatan daerah",
    "pad",
    "tkdd",
    "pendapatan lainnya",
    "belanja daerah",
    "belanja lainnya",
    "pembiayaan daerah",
    "penerimaan pembiayaan daerah",
    "pengeluaran pembiayaan daerah",
}


@dataclass(frozen=True)
class DJPKBudgetLine:
    """Single row from a DJPK Kemenkeu APBD export."""

    account: str
    budget_allocated: float
    budget_realized: float
    realization_pct: float
    is_aggregate: bool = False


def load_djpk_apbd(path: Path | str) -> list[DJPKBudgetLine]:
    """Parse a DJPK Kemenkeu APBD SpreadsheetML `.xls` file into structured rows."""
    p = Path(path)
    tree = ET.parse(p)
    root = tree.getroot()

    rows = root.findall(".//ss:Worksheet/ss:Table/ss:Row", _SS_NS)
    if not rows:
        # Fallback for XML without namespace prefixes
        rows = root.findall(".//Row")

    parsed: list[DJPKBudgetLine] = []
    seen_pairs: set[tuple[str, float, float]] = set()

    for idx, row in enumerate(rows):
        cells = row.findall("ss:Cell/ss:Data", _SS_NS) or row.findall("Cell/Data")
        vals = [(c.text or "").strip() for c in cells]
        if len(vals) < 3:
            continue
        # Skip header row
        if idx == 0 and vals[0].lower() == "akun":
            continue

        account = vals[0]
        allocated = parse_currency(vals[1]) or 0.0
        realized = parse_currency(vals[2]) or 0.0
        pct = parse_currency(vals[3]) if len(vals) >= 4 else None
        if pct is None:
            pct = (realized / allocated * 100.0) if allocated > 0 else 0.0

        # DJPK exports sometimes duplicate identical rows (e.g. Belanja Pegawai listed twice)
        dedup_key = (account.lower(), allocated, realized)
        if dedup_key in seen_pairs:
            continue
        seen_pairs.add(dedup_key)

        parsed.append(
            DJPKBudgetLine(
                account=account,
                budget_allocated=allocated,
                budget_realized=realized,
                realization_pct=round(pct, 2),
                is_aggregate=account.lower() in _AGGREGATE_ACCOUNTS,
            )
        )

    return parsed


def djpk_lines_to_transactions(
    lines: list[DJPKBudgetLine],
    region: str = "Regional APBD",
    month: int = 12,
    source_url: str = "https://djpk.kemenkeu.go.id/portal/data/apbd",
    include_aggregates: bool = False,
) -> list[FiscalTransaction]:
    """Convert DJPK APBD lines into FiscalTransaction items for statistical auditing."""
    txs: list[FiscalTransaction] = []
    for idx, line in enumerate(lines, start=1):
        if not include_aggregates and line.is_aggregate:
            continue
        if line.budget_realized <= 0:
            continue
        category = "belanja" if "belanja" in line.account.lower() else (
            "pendapatan" if any(k in line.account.lower() for k in ("pendapatan", "pajak", "retribusi", "pad"))
            else "pembiayaan"
        )
        txs.append(
            FiscalTransaction(
                tx_id=f"DJPK-{idx:03d}:{line.account[:32]}",
                institution=region,
                region=region,
                category=category,
                amount=line.budget_realized,
                month=month,
                vendor_id=None,
                hps_estimate=line.budget_allocated if line.budget_allocated > 0 else None,
                source_url=source_url,
            )
        )
    return txs
