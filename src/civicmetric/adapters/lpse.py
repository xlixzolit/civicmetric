"""Adapter for Indonesia LPSE / SIRUP LKPP / Opentender procurement exports (CSV or JSON).

Maps common Indonesian electronic procurement column names (e.g., `kode_paket`, `nama_satker`,
`nilai_hps`, `nilai_kontrak`, `npwp_pemenang`, `jumlah_peserta`, `peserta_menawar`,
`tanggal_pengumuman`, `tanggal_penutupan`, `metode_pemilihan`) directly into
`FiscalTransaction` objects with zero external dependencies.
"""

from __future__ import annotations

import csv
from datetime import datetime
import json
from pathlib import Path
from typing import Any, Mapping

from ..schemas import FiscalTransaction, parse_currency

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y-%m-%dT%H:%M:%S",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
)


def _first_present(row: Mapping[str, Any], keys: tuple[str, ...]) -> Any:
    lowered = {str(k).strip().lower(): v for k, v in row.items()}
    for k in keys:
        val = lowered.get(k)
        if val is not None and str(val).strip() != "":
            return val
    return None


def _parse_date(val: Any) -> datetime | None:
    if not val:
        return None
    text = str(val).strip().replace("Z", "")
    # Strip timezone offset if ISO format
    if len(text) > 19 and text[19] in {"+", "-"}:
        text = text[:19]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text[:19] if "T" in fmt else text[:10], fmt)
        except ValueError:
            continue
    return None


def _parse_int(val: Any) -> int | None:
    if val is None:
        return None
    text = str(val).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def _normalize_method(val: Any) -> str | None:
    if not val:
        return None
    low = str(val).strip().lower()
    if "langsung" in low:
        return "pengadaan_langsung"
    if "katalog" in low or "e-purchasing" in low or "epurchasing" in low:
        return "e_katalog"
    if "penunjukan" in low:
        return "penunjukan_langsung"
    if "tender" in low or "lelang" in low or "seleksi" in low:
        return "tender"
    return low


def _row_to_transaction(
    row: Mapping[str, Any],
    idx: int,
    default_source_url: str,
) -> FiscalTransaction | None:
    amount = parse_currency(
        _first_present(
            row,
            ("nilai_kontrak", "harga_negosiasi", "nilai_penawaran", "nilai_pagu", "pagu", "amount"),
        )
    )
    if amount is None or amount <= 0:
        return None

    hps = parse_currency(_first_present(row, ("nilai_hps", "hps", "hps_estimate")))
    tx_id = str(
        _first_present(row, ("kode_paket", "kd_lelang", "id_paket", "kode_rup", "tx_id"))
        or f"LPSE-{idx:04d}"
    ).strip()
    institution = str(
        _first_present(row, ("nama_satker", "satker", "kementerian_lembaga_pd", "instansi", "institution"))
        or "Unknown Satker"
    ).strip()
    region = str(
        _first_present(row, ("provinsi", "kabupaten_kota", "lokasi", "region")) or "Indonesia"
    ).strip()
    category = str(
        _first_present(row, ("jenis_pengadaan", "kategori", "category")) or "pengadaan"
    ).strip().lower()
    vendor_raw = _first_present(row, ("npwp_pemenang", "nama_pemenang", "pemenang", "vendor_id"))
    vendor_id = str(vendor_raw).strip() if vendor_raw else None

    reg_bidders = _parse_int(
        _first_present(row, ("jumlah_peserta", "peserta_daftar", "registered_bidders"))
    )
    bidder_count = _parse_int(
        _first_present(row, ("peserta_menawar", "jumlah_penawar", "bidder_count"))
    )

    dt_start = _parse_date(
        _first_present(row, ("tanggal_pengumuman", "tgl_pengumuman", "tgl_buat", "start_date"))
    )
    dt_end = _parse_date(
        _first_present(row, ("tanggal_penutupan", "tgl_akhir_penawaran", "tanggal_kontrak", "end_date"))
    )
    submission_days = _parse_int(_first_present(row, ("submission_days", "lama_penawaran_hari")))
    if submission_days is None and dt_start and dt_end and dt_end >= dt_start:
        submission_days = (dt_end - dt_start).days

    month = _parse_int(_first_present(row, ("bulan", "month")))
    if month is None:
        ref_dt = dt_end or dt_start
        month = ref_dt.month if ref_dt else 1

    method = _normalize_method(
        _first_present(row, ("metode_pemilihan", "metode", "procurement_method"))
    )
    src = str(_first_present(row, ("source_url", "url", "tautan")) or default_source_url).strip()

    return FiscalTransaction(
        tx_id=tx_id,
        institution=institution,
        region=region,
        category=category,
        amount=amount,
        month=month,
        vendor_id=vendor_id,
        hps_estimate=hps,
        bidder_count=bidder_count,
        registered_bidders=reg_bidders,
        submission_days=submission_days,
        procurement_method=method,
        source_url=src,
    )


def load_lpse_procurement(
    path: Path | str,
    default_source_url: str = "https://sirup.lkpp.go.id/",
) -> list[FiscalTransaction]:
    """Load Indonesia LPSE / SIRUP LKPP / Opentender CSV or JSON export into FiscalTransactions."""
    p = Path(path)
    txs: list[FiscalTransaction] = []

    if p.suffix.lower() == ".json":
        raw = json.loads(p.read_text(encoding="utf-8"))
        rows = raw.get("data", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        for idx, row in enumerate(rows, start=1):
            if isinstance(row, Mapping):
                tx = _row_to_transaction(row, idx, default_source_url)
                if tx is not None:
                    txs.append(tx)
    else:
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader, start=1):
                tx = _row_to_transaction(row, idx, default_source_url)
                if tx is not None:
                    txs.append(tx)

    return txs
