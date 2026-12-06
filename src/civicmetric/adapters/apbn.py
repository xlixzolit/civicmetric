"""Adapter for Indonesian Central Government Budget (APBN Kemenkeu / DJA) exports.

Supports CSV and JSON exports from Portal Data APBN Kemenkeu (data-apbn.kemenkeu.go.id)
or Directorate General of Budget (DJA) covering Ministries/Agencies (Kementerian/Lembaga),
budget functions, programs, and spending types (Belanja Pegawai, Barang, Modal, Bansos, etc.).
Zero external dependencies (Python stdlib only).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Iterable

from ..schemas import FiscalTransaction, parse_currency

DEFAULT_APBN_SOURCE_URL = "https://data-apbn.kemenkeu.go.id/"


@dataclass(frozen=True)
class APBNBudgetLine:
    """Single Kementerian/Lembaga (K/L) or central budget line from APBN."""

    year: int
    ministry: str
    spending_type: str  # e.g. Belanja Pegawai | Belanja Barang | Belanja Modal | Bantuan Sosial
    budget_allocated: float
    budget_realized: float
    realization_pct: float
    program: str = ""
    function_name: str = ""
    source_url: str = DEFAULT_APBN_SOURCE_URL


def _pick(row: dict, *keys: str) -> str:
    lowered = {str(k).strip().lower(): v for k, v in row.items()}
    for k in keys:
        val = lowered.get(k.lower())
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return ""


def _normalize_spending_bucket(spending_type: str) -> str:
    low = spending_type.lower()
    if "pegawai" in low or "personnel" in low:
        return "belanja_pegawai"
    if "modal" in low or "capital" in low:
        return "belanja_modal"
    if "barang" in low or "goods" in low:
        return "belanja_barang"
    if "sosial" in low or "bansos" in low or "subsidi" in low or "social" in low:
        return "belanja_sosial"
    if "bunga" in low or "utang" in low or "interest" in low:
        return "pembayaran_bunga"
    if "transfer" in low or "tkd" in low or "dana desa" in low:
        return "transfer_daerah"
    return "belanja_lainnya"


def _row_to_apbn_line(row: dict, default_year: int, default_source_url: str) -> APBNBudgetLine | None:
    ministry = _pick(
        row,
        "kementerian_lembaga",
        "nama_kl",
        "kementerian",
        "kl",
        "ministry",
        "agency",
        "institution",
        "ba_nama",
    )
    spending_type = _pick(
        row,
        "jenis_belanja",
        "akun",
        "belanja",
        "spending_type",
        "category",
    )
    if not ministry and not spending_type:
        return None

    allocated = parse_currency(
        _pick(row, "pagu", "pagu_anggaran", "anggaran", "budget_allocated", "allocated", "alokasi")
    )
    realized = parse_currency(
        _pick(row, "realisasi", "realisasi_anggaran", "budget_realized", "realized", "nilai_realisasi")
    )
    alloc_val = allocated if allocated is not None else 0.0
    real_val = realized if realized is not None else 0.0
    if alloc_val <= 0.0 and real_val <= 0.0:
        return None

    pct_raw = parse_currency(_pick(row, "persentase", "persen_realisasi", "realization_pct", "serapan"))
    pct = pct_raw if pct_raw is not None else ((real_val / alloc_val * 100.0) if alloc_val > 0 else 0.0)

    year_raw = _pick(row, "tahun", "tahun_anggaran", "year", "ta")
    try:
        year = int(float(year_raw)) if year_raw else default_year
    except ValueError:
        year = default_year

    program = _pick(row, "program", "nama_program", "kegiatan")
    function_name = _pick(row, "fungsi", "nama_fungsi", "function")
    source_url = _pick(row, "source_url", "sumber", "url") or default_source_url

    return APBNBudgetLine(
        year=year,
        ministry=ministry or "Pemerintah Pusat",
        spending_type=spending_type or "Belanja Pemerintah Pusat",
        budget_allocated=alloc_val,
        budget_realized=real_val,
        realization_pct=round(pct, 2),
        program=program,
        function_name=function_name,
        source_url=source_url,
    )


def load_apbn_budget(
    path: Path | str,
    default_year: int = 2024,
    default_source_url: str = DEFAULT_APBN_SOURCE_URL,
) -> list[APBNBudgetLine]:
    """Load central-government APBN rows from a CSV or JSON file."""
    p = Path(path)
    lines: list[APBNBudgetLine] = []

    if p.suffix.lower() == ".json":
        raw = json.loads(p.read_text(encoding="utf-8"))
        rows = raw if isinstance(raw, list) else raw.get("data") or raw.get("rows") or raw.get("items") or []
        for row in rows:
            if isinstance(row, dict):
                item = _row_to_apbn_line(row, default_year, default_source_url)
                if item is not None:
                    lines.append(item)
        return lines

    with p.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            item = _row_to_apbn_line(row, default_year, default_source_url)
            if item is not None:
                lines.append(item)
    return lines


def apbn_lines_to_transactions(
    lines: Iterable[APBNBudgetLine],
    month: int = 12,
    use_allocated_if_zero_realized: bool = True,
) -> list[FiscalTransaction]:
    """Convert APBNBudgetLine rows into FiscalTransaction records for statistical auditing."""
    txs: list[FiscalTransaction] = []
    for idx, line in enumerate(lines, start=1):
        amount = line.budget_realized
        if amount <= 0.0 and use_allocated_if_zero_realized:
            amount = line.budget_allocated
        if amount <= 0.0:
            continue
        txs.append(
            FiscalTransaction(
                tx_id=f"APBN-{line.year}-{idx:04d}:{line.ministry[:24]}",
                institution=line.ministry,
                region="Indonesia (APBN)",
                category=_normalize_spending_bucket(line.spending_type),
                amount=amount,
                month=month,
                vendor_id=None,
                hps_estimate=line.budget_allocated if line.budget_allocated > 0 else None,
                source_url=line.source_url,
                verifiability="verified_fiscal",
            )
        )
    return txs


def summarize_apbn_structure(lines: Iterable[APBNBudgetLine]) -> dict:
    """Summarize APBN composition (total budget, realization, personnel vs capital ratios, per-ministry)."""
    rows = list(lines)
    total_allocated = sum(r.budget_allocated for r in rows)
    total_realized = sum(r.budget_realized for r in rows)

    by_bucket: dict[str, dict[str, float]] = {}
    by_ministry: dict[str, dict[str, float]] = {}

    for r in rows:
        bucket = _normalize_spending_bucket(r.spending_type)
        b_entry = by_bucket.setdefault(bucket, {"allocated": 0.0, "realized": 0.0})
        b_entry["allocated"] += r.budget_allocated
        b_entry["realized"] += r.budget_realized

        m_entry = by_ministry.setdefault(r.ministry, {"allocated": 0.0, "realized": 0.0})
        m_entry["allocated"] += r.budget_allocated
        m_entry["realized"] += r.budget_realized

    def _share(bucket_key: str) -> float:
        denom = total_realized if total_realized > 0 else total_allocated
        if denom <= 0:
            return 0.0
        val = by_bucket.get(bucket_key, {}).get("realized" if total_realized > 0 else "allocated", 0.0)
        return round((val / denom) * 100.0, 2)

    ministry_summary = [
        {
            "ministry": name,
            "allocated": round(vals["allocated"], 2),
            "realized": round(vals["realized"], 2),
            "realization_pct": round(
                (vals["realized"] / vals["allocated"] * 100.0) if vals["allocated"] > 0 else 0.0,
                2,
            ),
        }
        for name, vals in sorted(by_ministry.items(), key=lambda kv: kv[1]["allocated"], reverse=True)
    ]

    return {
        "row_count": len(rows),
        "total_allocated": round(total_allocated, 2),
        "total_realized": round(total_realized, 2),
        "overall_realization_pct": round(
            (total_realized / total_allocated * 100.0) if total_allocated > 0 else 0.0,
            2,
        ),
        "shares_pct": {
            "belanja_pegawai": _share("belanja_pegawai"),
            "belanja_barang": _share("belanja_barang"),
            "belanja_modal": _share("belanja_modal"),
            "belanja_sosial": _share("belanja_sosial"),
            "pembayaran_bunga": _share("pembayaran_bunga"),
            "transfer_daerah": _share("transfer_daerah"),
            "belanja_lainnya": _share("belanja_lainnya"),
        },
        "by_ministry": ministry_summary,
    }
