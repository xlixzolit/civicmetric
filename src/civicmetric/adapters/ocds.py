"""Adapter for Open Contracting Data Standard (OCDS) JSON release packages.

Parses standard OCDS `releases[]` (buyer, tender, awards, suppliers, numberOfTenderers,
tenderPeriod) into `FiscalTransaction` objects for global procurement auditing.
"""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path

from ..schemas import FiscalTransaction


def _parse_iso_date(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def load_ocds_releases(path: Path | str, source_url: str = "") -> list[FiscalTransaction]:
    """Load an OCDS JSON release package (or list of releases) into FiscalTransaction items."""
    p = Path(path)
    with p.open("r", encoding="utf-8") as f:
        data = json.load(f)

    releases = data.get("releases", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    pkg_uri = data.get("uri", source_url) if isinstance(data, dict) else source_url

    txs: list[FiscalTransaction] = []
    for idx, rel in enumerate(releases, start=1):
        if not isinstance(rel, dict):
            continue
        ocid = rel.get("ocid") or rel.get("id") or f"OCDS-{idx}"
        buyer = (rel.get("buyer") or {}).get("name") or "Unknown Buyer"
        tender = rel.get("tender") or {}
        awards = rel.get("awards") or []

        tender_val = (tender.get("value") or {}).get("amount")
        category = tender.get("mainProcurementCategory") or "general"
        method = tender.get("procurementMethod")
        bidder_count = tender.get("numberOfTenderers")

        # Compute submission window in days from tenderPeriod
        period = tender.get("tenderPeriod") or {}
        start_dt = _parse_iso_date(period.get("startDate"))
        end_dt = _parse_iso_date(period.get("endDate"))
        submission_days: int | None = None
        if start_dt and end_dt and end_dt >= start_dt:
            submission_days = (end_dt - start_dt).days

        rel_dt = _parse_iso_date(rel.get("date")) or end_dt or start_dt
        month = rel_dt.month if rel_dt else 1

        if awards:
            for a_idx, award in enumerate(awards, start=1):
                amt = (award.get("value") or {}).get("amount")
                if amt is None:
                    amt = tender_val
                if not amt or float(amt) <= 0:
                    continue
                suppliers = award.get("suppliers") or []
                vendor_id = None
                if suppliers and isinstance(suppliers[0], dict):
                    vendor_id = suppliers[0].get("id") or suppliers[0].get("name")
                award_dt = _parse_iso_date(award.get("date"))
                txs.append(
                    FiscalTransaction(
                        tx_id=f"{ocid}:A{a_idx}",
                        institution=str(buyer),
                        region="ocds",
                        category=str(category),
                        amount=float(amt),
                        month=award_dt.month if award_dt else month,
                        vendor_id=str(vendor_id) if vendor_id else None,
                        hps_estimate=float(tender_val) if tender_val and float(tender_val) > 0 else None,
                        bidder_count=int(bidder_count) if bidder_count is not None else None,
                        submission_days=submission_days,
                        procurement_method=str(method) if method else None,
                        source_url=str(pkg_uri or ""),
                    )
                )
        elif tender_val and float(tender_val) > 0:
            txs.append(
                FiscalTransaction(
                    tx_id=str(ocid),
                    institution=str(buyer),
                    region="ocds",
                    category=str(category),
                    amount=float(tender_val),
                    month=month,
                    vendor_id=None,
                    hps_estimate=float(tender_val),
                    bidder_count=int(bidder_count) if bidder_count is not None else None,
                    submission_days=submission_days,
                    procurement_method=str(method) if method else None,
                    source_url=str(pkg_uri or ""),
                )
            )
    return txs
